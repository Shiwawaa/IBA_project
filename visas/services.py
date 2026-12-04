"""Visa application workflow. The only code that changes an application; every step is audited.

Customer:  create -> upload documents -> accept conditions -> declare payment (status PAYMENT)
Payments:  confirmed -> SUBMITTED ; refused -> back to DRAFT with the reason  (see payments/services.py)
Staff:     request documents <-> customer resubmits ; filed with the country ; granted (visa file) ; refused
"""
import logging
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from core import audit
from travel.models import EntryRule

from .models import VisaApplication, VisaDocument

log = logging.getLogger(__name__)

CONSENT_VERSION = "visa-2026-12-v1"
REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
S = VisaApplication.Status


class VisaError(Exception):
    """Message safe to show to the user."""


def available_rules():
    """Visas IBA handles: published country, e-visa or embassy visa, with an IBA fee."""
    return (EntryRule.objects.filter(country__published=True, iba_fee_xaf__isnull=False,
                                     regime__in=[EntryRule.Regime.E_VISA, EntryRule.Regime.EMBASSY])
            .select_related("country").prefetch_related("documents"))


def _new_reference():
    for _attempt in range(20):
        ref = "VS" + "".join(secrets.choice(REFERENCE_ALPHABET) for _position in range(6))
        if not VisaApplication.objects.filter(reference=ref).exists():
            return ref
    raise VisaError(_("Impossible de créer la demande. Réessayez."))


def create_application(customer, rule, *, first_name, last_name, travel_from, travel_to, booking=None,
                       request=None):
    if not available_rules().filter(pk=rule.pk).exists():
        raise VisaError(_("IBA ne traite pas encore ce visa en ligne : contactez-nous."))
    if travel_to < travel_from:
        raise VisaError(_("La date de départ est avant la date d'arrivée."))
    if travel_from < timezone.localdate():
        raise VisaError(_("La date d'arrivée est déjà passée."))
    app = VisaApplication.objects.create(
        reference=_new_reference(), customer=customer, rule=rule, booking=booking,
        first_name=first_name.strip(), last_name=last_name.strip(), travel_from=travel_from, travel_to=travel_to,
        fee_xaf=rule.iba_fee_xaf)
    audit.record("visa.created", app, request=request, after={"country": rule.country_id, "fee_xaf": app.fee_xaf})
    return app


def missing_documents(app):
    """Mandatory documents of the rule that have no file yet."""
    sent = set(app.documents.exclude(required=None).values_list("required_id", flat=True))
    return [d for d in app.rule.documents.all() if d.mandatory and d.pk not in sent]


def upload_document(app, required, uploaded, *, request=None):
    """Add (or replace) the file for one required document. `uploaded` must already be validated."""
    if not app.editable_by_customer:
        raise VisaError(_("Cette demande ne peut plus être modifiée."))
    if required.rule_id != app.rule_id:
        raise VisaError(_("Document inconnu pour ce visa."))
    with transaction.atomic():
        for old in app.documents.filter(required=required):
            old.file.delete(save=False)
            old.delete()
        doc = VisaDocument.objects.create(application=app, required=required, label=required.label_fr, file=uploaded)
        audit.record("visa.document_uploaded", app, request=request, after={"document": required.label_fr})
    return doc


def accept_conditions(app, *, request=None):
    app.consent_version, app.consent_at = CONSENT_VERSION, timezone.now()
    app.save(update_fields=["consent_version", "consent_at", "updated_at"])
    audit.record("visa.conditions_accepted", app, request=request, after={"version": CONSENT_VERSION})


def check_ready_to_pay(app):
    if app.status != S.DRAFT:
        raise VisaError(_("Cette demande ne peut pas être payée maintenant."))
    if missing_documents(app):
        raise VisaError(_("Envoyez d'abord tous les documents obligatoires."))
    if app.consent_version != CONSENT_VERSION:
        raise VisaError(_("Acceptez d'abord les conditions (le paiement ne garantit pas l'obtention du visa)."))


# ------------------------------------------------- called by payments/services.py
def on_payment_declared(app):
    app.status = S.PAYMENT
    app.save(update_fields=["status", "updated_at"])


def on_payment_confirmed(app, request=None):
    _move(app, S.SUBMITTED, request=request, message="")


def on_payment_rejected(app, reason, request=None):
    _move(app, S.DRAFT, request=request, message=reason, notify=False)   # the payment e-mail tells the reason


# ------------------------------------------------------------------ staff steps
ALLOWED = {
    S.DOCS_REQUESTED: (S.SUBMITTED, S.FILED),
    S.SUBMITTED: (S.DOCS_REQUESTED,),          # customer sent the requested documents
    S.FILED: (S.SUBMITTED,),
    S.GRANTED: (S.SUBMITTED, S.FILED),
    S.REFUSED: (S.SUBMITTED, S.FILED, S.DOCS_REQUESTED),
}


def _move(app, new_status, *, request=None, message=None, notify=True):
    old = app.status
    app.status = new_status
    fields = ["status", "updated_at"]
    if message is not None:
        app.customer_message = message
        fields.append("customer_message")
    app.save(update_fields=fields)
    audit.record("visa.status", app, request=request, before={"status": old}, after={"status": new_status})
    if notify:
        transaction.on_commit(lambda: send_status_email(app, request))
    return app


def change_status(app, new_status, *, message="", request=None, visa_file=None):
    """Staff (or the customer resubmitting) moves the application forward."""
    with transaction.atomic():
        app = VisaApplication.objects.select_for_update().get(pk=app.pk)
        if app.status not in ALLOWED.get(new_status, ()):
            raise VisaError(_("Ce changement de statut n'est pas possible."))
        message = (message or "").strip()
        if new_status in (S.DOCS_REQUESTED, S.REFUSED) and not message:
            raise VisaError(_("Écrivez un message au client (documents attendus ou motif)."))
        if new_status == S.SUBMITTED and missing_documents(app):
            raise VisaError(_("Envoyez d'abord tous les documents obligatoires."))
        if new_status == S.GRANTED:
            if not visa_file:
                raise VisaError(_("Joignez le visa obtenu."))
            app.visa_file = visa_file
            app.save(update_fields=["visa_file"])
        return _move(app, new_status, request=request, message=message)


def send_status_email(app, request=None):
    site = (getattr(settings, "IBA_SITE_URL", "") or (request.build_absolute_uri("/") if request else "")).rstrip("/")
    profile = getattr(app.customer, "profile", None)
    language = getattr(profile, "preferred_language", None) or settings.LANGUAGE_CODE
    with translation.override(language):
        context = {"a": app, "status": app.status_label,
                   "url": site + reverse("visas:application", args=[app.reference])}
        subject = render_to_string("visas/emails/status_subject.txt", context).strip()
        body = render_to_string("visas/emails/status_body.txt", context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [app.customer.email])
    except Exception:  # noqa: BLE001
        log.exception("Visa status e-mail not sent (application %s)", app.pk)
