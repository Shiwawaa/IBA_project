"""E-ticket issued by IBA after payment: attached by staff, e-mailed to the customer, downloaded by them."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from core import audit

from .models import Booking
from .services import BookingError

log = logging.getLogger(__name__)


def attach_ticket(booking, uploaded, *, request=None):
    """Store (or replace) the e-ticket of a PAID booking, then tell the customer. The file must be validated."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        if booking.status != Booking.Status.CONFIRMED:
            raise BookingError(_("Le billet ne peut être émis que pour une réservation payée."))
        replaced = bool(booking.ticket_file)
        booking.ticket_file = uploaded
        booking.ticket_issued_at = timezone.now()
        booking.save(update_fields=["ticket_file", "ticket_issued_at"])
        audit.record("booking.ticket_replaced" if replaced else "booking.ticket_issued", booking, request=request)
        transaction.on_commit(lambda: _send_ticket_ready(booking, request))
    return booking


def _send_ticket_ready(booking, request):
    site = getattr(settings, "IBA_SITE_URL", "") or (request.build_absolute_uri("/") if request else "")
    profile = getattr(booking.customer, "profile", None) if booking.customer_id else None
    language = getattr(profile, "preferred_language", None) or settings.LANGUAGE_CODE
    context = {"b": booking, "booking_url": site.rstrip("/") + reverse("booking:detail", args=[booking.pnr])}
    with translation.override(language):
        subject = render_to_string("booking/emails/ticket_subject.txt", context).strip()
        body = render_to_string("booking/emails/ticket_body.txt", context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [booking.contact_email])
    except Exception:  # noqa: BLE001  (the ticket is attached; the customer also sees it on the site)
        log.exception("Ticket e-mail not sent (booking %s)", booking.pk)
