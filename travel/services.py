"""Travel notebook of a booking: destination, trip dates, each passenger's documents and checks."""
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from core import audit

from . import checks
from .models import Country, EntryRule, TravelDocuments

log = logging.getLogger(__name__)

# Version of the consent text shown before uploading passport / visa scans (stored with each consent).
CONSENT_VERSION = "2026-12-v1"
# Scans are deleted this many days after the last day of the trip (dates typed by the customer are kept).
SCAN_RETENTION_DAYS = 30


def destination(booking):
    code = booking.outbound.destination.country_code
    return Country.objects.filter(code=code).first() if code else None


def trip_for(booking):
    local = timezone.localtime
    if booking.inbound_id:
        return checks.Trip(arrival=local(booking.outbound.arrival).date(),
                           leave=local(booking.inbound.departure).date(),
                           back=local(booking.inbound.arrival).date())
    return checks.Trip(arrival=local(booking.outbound.arrival).date(), leave=None, back=None)


def rule_for(country, nationality):
    if country is None or not country.published:
        return None
    return EntryRule.objects.filter(country=country, nationality=nationality).prefetch_related("documents").first()


def documents_for(passenger):
    docs, _created = TravelDocuments.objects.get_or_create(passenger=passenger)
    return docs


def notebook(booking):
    """{country, trip, passengers: [{passenger, docs, rule, checks, complete}], complete}"""
    country = destination(booking)
    trip = trip_for(booking)
    rows = []
    for passenger in booking.passengers.all():
        docs = documents_for(passenger)
        rule = rule_for(country, docs.nationality)
        if country is None:
            result = [checks.Check("country", checks.ERROR, _("Pays de destination inconnu : contactez IBA."))]
        else:
            result = checks.evaluate(trip, country, rule, docs)
        rows.append({"passenger": passenger, "docs": docs, "rule": rule, "checks": result,
                     "complete": checks.is_complete(result)})
    return {"country": country, "trip": trip, "passengers": rows,
            "complete": bool(rows) and all(r["complete"] for r in rows)}


def save_documents(docs, data, *, request=None):
    """Store what the customer entered. Scans are kept only with the consent of the current version."""
    with transaction.atomic():
        fields = ["nationality", "passport_expires_on", "visa_valid_from", "visa_valid_until",
                  "yellow_fever_vaccinated"]
        for name in fields:
            setattr(docs, name, data[name])
        if data.get("passport_scan") or data.get("visa_scan"):
            docs.consent_version, docs.consent_at = CONSENT_VERSION, timezone.now()
            fields += ["consent_version", "consent_at"]
            for name in ("passport_scan", "visa_scan"):
                if data.get(name):
                    setattr(docs, name, data[name])
                    fields.append(name)
            docs.scans_deleted_at = None
            fields.append("scans_deleted_at")
        docs.save(update_fields=fields + ["updated_at"])
        # No personal data in the audit log: only which passenger's notebook changed.
        audit.record("travel.documents_updated", docs, request=request,
                     actor_label=None if getattr(request, "user", None) and request.user.is_authenticated
                     else audit.CUSTOMER)
    return docs


def acknowledge_advice(booking, *, request=None):
    now = timezone.now()
    for passenger in booking.passengers.all():
        docs = documents_for(passenger)
        if docs.advice_read_at is None:
            docs.advice_read_at = now
            docs.save(update_fields=["advice_read_at", "updated_at"])


def purge_old_scans(today=None):
    """Delete passport / visa scans SCAN_RETENTION_DAYS after the trip. Returns how many notebooks were purged."""
    today = today or timezone.localdate()
    purged = 0
    candidates = (TravelDocuments.objects.filter(scans_deleted_at__isnull=True)
                  .exclude(passport_scan="", visa_scan="")
                  .select_related("passenger__booking__outbound", "passenger__booking__inbound"))
    for docs in candidates:
        booking = docs.passenger.booking
        if trip_for(booking).last_day + timedelta(days=SCAN_RETENTION_DAYS) >= today:
            continue
        for field in (docs.passport_scan, docs.visa_scan):
            if field:
                try:
                    field.delete(save=False)
                except Exception:  # noqa: BLE001  (file already gone: still clear the reference)
                    log.warning("Scan of travel documents %s could not be deleted", docs.pk)
        docs.passport_scan = docs.visa_scan = ""
        docs.scans_deleted_at = timezone.now()
        docs.save(update_fields=["passport_scan", "visa_scan", "scans_deleted_at", "updated_at"])
        audit.record("travel.scans_purged", docs)
        purged += 1
    return purged
