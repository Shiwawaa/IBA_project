"""Logique métier de réservation : disponibilité, blocage des places, PNR, annulation.

Les places sont décrémentées par un UPDATE conditionnel atomique
(seats_available >= n) : impossible de survendre, même avec des
réservations simultanées, quel que soit le moteur de base de données.
"""
import re
import secrets
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Min
from django.db.models.functions import Least, TruncDate
from django.utils import timezone
from django.utils.translation import gettext as _

from core import audit

from .models import Booking, Flight, Passenger
from .text import norm

XAF_PER_EUR = Decimal("655.957")  # official fixed FCFA / euro parity
HOLD_HOURS = 24                   # hold duration before payment
MIN_LEAD = timedelta(hours=1)     # we no longer sell less than 1 h before departure
PNR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without I, O, 0, 1
PNR_RE = re.compile(r"^[A-Z0-9]{5,50}$")


class BookingError(Exception):
    """Erreur affichable à l'utilisateur."""


def _sellable(qs, seats=1, now=None):
    now = now or timezone.now()
    return qs.filter(is_active=True, seats_available__gte=seats, departure__gt=now + MIN_LEAD)


def search_flights(origin, destination, day, seats=1):
    expire_holds()
    qs = Flight.objects.filter(origin_id=origin, destination_id=destination, departure__date=day)
    return _sellable(qs, seats).select_related("origin", "destination").order_by("departure")


def day_prices(origin, destination, start, end, seats=1):
    """{date: prix mini} pour chaque jour ayant un vol vendable entre start et end."""
    qs = Flight.objects.filter(origin_id=origin, destination_id=destination,
                               departure__date__range=(start, end))
    rows = (_sellable(qs, seats).annotate(d=TruncDate("departure"))
            .values("d").annotate(p=Min("price_xaf")))
    return {r["d"]: r["p"] for r in rows}


def served_destinations(origin):
    """Codes des aéroports desservis au départ de `origin` (vols vendables)."""
    qs = Flight.objects.filter(origin_id=origin)
    return set(_sellable(qs).order_by().values_list("destination_id", flat=True))


def available_dates(origin, destination, days=120):
    expire_holds()
    today = timezone.localdate()
    qs = Flight.objects.filter(origin_id=origin, destination_id=destination,
                               departure__date__range=(today, today + timedelta(days=days)))
    rows = _sellable(qs).annotate(d=TruncDate("departure")).values_list("d", flat=True)
    return sorted(set(rows))


def _release(booking):
    for flight_id in filter(None, (booking.outbound_id, booking.inbound_id)):
        Flight.objects.filter(pk=flight_id).update(
            seats_available=Least(F("seats_available") + booking.passengers_count, F("seats_total"))
        )


def expire_holds(now=None):
    """Annule les réservations non payées à échéance et libère leurs places."""
    now = now or timezone.now()
    with transaction.atomic():
        # A booking whose payment is being checked by IBA is not expired: the hold is paused.
        for booking in Booking.objects.select_for_update().filter(
                status=Booking.Status.PENDING, expires_at__lte=now).exclude(payments__status="DECLARED"):
            _release(booking)
            booking.status = Booking.Status.EXPIRED
            booking.save(update_fields=["status"])
            audit.record("booking.expired", booking, before={"status": "PENDING"}, after={"status": "EXPIRED"})


def cancel_booking(booking, allowed=(Booking.Status.PENDING, Booking.Status.CONFIRMED), *,
                   request=None, actor_label=None):
    """`allowed` is checked on the locked row, so it holds even if the status just changed.

    `request` / `actor_label` only feed the audit log (staff user, or "client" for a customer).
    """
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        if booking.status not in allowed:
            raise BookingError(_("Cette réservation ne peut plus être annulée."))
        if hasattr(booking, "invoice_line"):
            raise BookingError(_("Cette réservation est déjà facturée : contactez la comptabilité."))
        if booking.payments.filter(status__in=["DECLARED", "PENDING"]).exists():   # payment in progress
            raise BookingError(_("Un paiement est en cours de vérification : il doit d'abord être confirmé ou refusé."))  # noqa: E501
        before = booking.status
        _release(booking)
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status"])
        audit.record("booking.cancelled", booking, request=request, actor_label=actor_label,
                     before={"status": before}, after={"status": booking.status})
    return booking


def mark_paid(booking, *, request=None):
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        if booking.status != Booking.Status.PENDING:
            raise BookingError(_("Seule une réservation en attente peut être marquée payée."))
        booking.status = Booking.Status.CONFIRMED
        booking.paid_at = timezone.now()
        booking.save(update_fields=["status", "paid_at"])
        audit.record("booking.paid", booking, request=request,
                     before={"status": "PENDING"}, after={"status": booking.status, "total_xaf": booking.total_xaf})
    return booking


def _new_pnr():
    for _attempt in range(20):   # not "_": that name is gettext in this module
        pnr = "".join(secrets.choice(PNR_ALPHABET) for _position in range(6))
        if not Booking.objects.filter(pnr=pnr).exists():
            return pnr
    raise BookingError(_("Impossible de générer un numéro de réservation. Réessayez."))


def find_booking(pnr, surname):
    """The booking with this PNR having a passenger with this surname (accents and case ignored), or None."""
    pnr = (pnr or "").strip().upper()
    surname = norm(surname or "")
    if not (PNR_RE.match(pnr) and surname):
        return None
    candidate = Booking.objects.filter(pnr=pnr).prefetch_related("passengers").first()
    if candidate and any(norm(p.last_name) == surname for p in candidate.passengers.all()):
        return candidate
    return None


@transaction.atomic
def create_booking(*, outbound_id, inbound_id, passengers, email, phone, customer=None, company=None,
                   on_credit=False):
    """Crée la réservation et bloque les places. Tout ou rien.

    `customer` / `company`: the logged-in account and its company, if any (both optional).
    `on_credit`: billed to `company` on its next invoice. Checked against the credit limit with the
    company row locked, so two simultaneous bookings cannot both use the last of the credit.
    The booking is then confirmed at once (no payment hold).
    """
    expire_holds()
    seats = len(passengers)
    ids = [outbound_id] + ([inbound_id] if inbound_id else [])
    flights = {f.pk: f for f in Flight.objects.filter(pk__in=ids)}
    if len(flights) != len(set(ids)):
        raise BookingError(_("Ce vol n'existe plus."))
    out = flights[outbound_id]
    inn = flights.get(inbound_id) if inbound_id else None
    now = timezone.now()
    for f in (out, inn):
        if f and (not f.is_active or f.departure <= now + MIN_LEAD):
            raise BookingError(_("Le vol %(number)s n'est plus ouvert à la vente.") % {"number": f.number})
    if inn and (inn.origin_id != out.destination_id or inn.destination_id != out.origin_id
                or inn.departure <= out.arrival):
        raise BookingError(_("Le vol retour choisi n'est pas compatible avec le vol aller."))

    for pk in ids:  # atomic seat reservation, all rolled back on failure
        if not Flight.objects.filter(pk=pk, seats_available__gte=seats).update(
                seats_available=F("seats_available") - seats):
            raise BookingError(_("Désolé, il n'y a plus assez de places sur ce vol. Relancez la recherche."))

    total = seats * (out.price_xaf + (inn.price_xaf if inn else 0))
    expires = min(now + timedelta(hours=HOLD_HOURS), out.departure - timedelta(hours=2))
    status, mode = Booking.Status.PENDING, Booking.PaymentMode.PREPAID
    if on_credit:
        from accounts.models import Company
        from billing import credit
        if company is None:
            raise BookingError(_("Le paiement à crédit est réservé aux comptes entreprise."))
        company = Company.objects.select_for_update().get(pk=company.pk)
        if not credit.fits(company, total):
            raise BookingError(_("Cette réservation dépasse le crédit disponible de votre entreprise. Payez-la maintenant ou contactez IBA."))  # noqa: E501
        status, mode = Booking.Status.CONFIRMED, Booking.PaymentMode.CREDIT
    booking = Booking.objects.create(
        pnr=_new_pnr(), outbound=out, inbound=inn, passengers_count=seats,
        total_xaf=total, contact_email=email, contact_phone=phone, expires_at=expires,
        customer=customer, company=company, status=status, payment_mode=mode,
    )
    if on_credit:
        audit.record("booking.on_credit", booking, actor=customer,
                     after={"company": company.name, "total_xaf": total})
    Passenger.objects.bulk_create(
        Passenger(booking=booking, first_name=p["first_name"], last_name=p["last_name"])
        for p in passengers
    )
    return booking
