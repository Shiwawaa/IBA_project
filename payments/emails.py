"""E-mails sent to the customer when IBA decides on a payment (in the customer's language)."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation

log = logging.getLogger(__name__)


def _site_url(request):
    configured = getattr(settings, "IBA_SITE_URL", "")
    if configured:
        return configured.rstrip("/")
    return request.build_absolute_uri("/").rstrip("/") if request is not None else ""


def _language(booking):
    profile = getattr(booking.customer, "profile", None) if booking.customer_id else None
    return getattr(profile, "preferred_language", None) or translation.get_language() or settings.LANGUAGE_CODE


def send_payment_decision(payment, request=None):
    """Called after the decision is committed. A mail failure never undoes the decision; it is logged."""
    if payment.invoice_id:
        return _send_invoice_payment_decision(payment, request)
    if payment.visa_application_id:
        return _send_visa_payment_decision(payment, request)
    booking = payment.booking
    site = _site_url(request)
    context = {
        "p": payment, "b": booking,
        "booking_url": site + reverse("booking:detail", args=[booking.pnr]),
        "receipt_url": site + reverse("payments:receipt", args=[booking.pnr]),
        "pay_url": site + reverse("payments:pay", args=[booking.pnr]),
    }
    template = "confirmed" if payment.status == "CONFIRMED" else "rejected"
    with translation.override(_language(booking)):
        subject = render_to_string(f"payments/emails/{template}_subject.txt", context).strip()
        body = render_to_string(f"payments/emails/{template}_body.txt", context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [booking.contact_email])
    except Exception:  # noqa: BLE001  (SMTP down: staff decision stands, customer sees it on the site)
        log.exception("Payment e-mail not sent (payment %s)", payment.pk)


def _send_invoice_payment_decision(payment, request):
    invoice = payment.invoice
    site = _site_url(request)
    context = {"p": payment, "i": invoice,
               "invoice_url": site + reverse("billing:invoice", args=[invoice.number]),
               "pay_url": site + reverse("payments:pay_invoice", args=[invoice.number])}
    template = "invoice_confirmed" if payment.status == "CONFIRMED" else "invoice_rejected"
    recipients = {invoice.company.billing_email}
    if payment.declared_by_id:
        recipients.add(payment.declared_by.email)
    with translation.override(settings.LANGUAGE_CODE):
        subject = render_to_string(f"payments/emails/{template}_subject.txt", context).strip()
        body = render_to_string(f"payments/emails/{template}_body.txt", context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, sorted(recipients))
    except Exception:  # noqa: BLE001
        log.exception("Invoice payment e-mail not sent (payment %s)", payment.pk)


def _send_visa_payment_decision(payment, request):
    """Only a refusal needs this e-mail: a confirmation is announced by the visa status e-mail."""
    if payment.status != "REJECTED":
        return
    app = payment.visa_application
    site = _site_url(request)
    context = {"p": payment, "a": app, "url": site + reverse("visas:application", args=[app.reference])}
    profile = getattr(app.customer, "profile", None)
    language = getattr(profile, "preferred_language", None) or settings.LANGUAGE_CODE
    with translation.override(language):
        subject = render_to_string("payments/emails/visa_rejected_subject.txt", context).strip()
        body = render_to_string("payments/emails/visa_rejected_body.txt", context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [app.customer.email])
    except Exception:  # noqa: BLE001
        log.exception("Visa payment e-mail not sent (payment %s)", payment.pk)
