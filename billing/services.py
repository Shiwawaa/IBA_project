"""Invoice generation, delivery and reminders. Run once a day by `manage.py billing_daily` (or the cron URL).

Every step is safe to run twice: a booking is invoiced once (unique line), an invoice is e-mailed once
(sent_at), a reminder at most once a day (last_reminder_on).
"""
import calendar
import logging
from datetime import date, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import Company, CompanyMember
from booking.models import Booking
from core import audit

from .models import Invoice, InvoiceCounter, InvoiceLine

log = logging.getLogger(__name__)

REMIND_DAYS_BEFORE_DUE = 3
OVERDUE_REMINDER_EVERY_DAYS = 7


# ----------------------------------------------------------------- periods --
def period_for(day, cycle):
    """(first day, last day) of the billing period containing `day`."""
    last = calendar.monthrange(day.year, day.month)[1]
    if cycle == Company.BillingCycle.FORTNIGHT:
        if day.day <= 15:
            return date(day.year, day.month, 1), date(day.year, day.month, 15)
        return date(day.year, day.month, 16), date(day.year, day.month, last)
    return date(day.year, day.month, 1), date(day.year, day.month, last)


def _next_invoice_number(year):
    InvoiceCounter.objects.get_or_create(year=year)
    counter = InvoiceCounter.objects.select_for_update().get(year=year)
    counter.last += 1
    counter.save(update_fields=["last"])
    return f"FA-{year}-{counter.last:05d}"


def _line_text(booking):
    out = booking.outbound
    trip = f"{out.origin.city} → {out.destination.city}"
    if booking.inbound_id:
        trip += " (aller-retour)"
    names = ", ".join(f"{p.first_name} {p.last_name}" for p in booking.passengers.all())
    return f"{booking.pnr} · {trip} · {timezone.localtime(out.departure):%d/%m/%Y} · {names}"[:255]


# -------------------------------------------------------------- generation --
def generate_invoices(today=None):
    """Invoice every credit booking of a period that has ended. Returns the new invoices."""
    today = today or timezone.localdate()
    created = []
    pending = (Booking.objects.filter(payment_mode=Booking.PaymentMode.CREDIT, status=Booking.Status.CONFIRMED,
                                      invoice_line__isnull=True, company__isnull=False)
               .select_related("company", "outbound__origin", "outbound__destination")
               .prefetch_related("passengers").order_by("created_at"))
    groups = {}
    for booking in pending:
        start, end = period_for(timezone.localtime(booking.created_at).date(), booking.company.billing_cycle)
        if end < today:                                    # only closed periods
            groups.setdefault((booking.company, start, end), []).append(booking)
    for (company, start, end), bookings in groups.items():
        invoice = _create_invoice(company, start, end, bookings, today)
        if invoice:
            created.append(invoice)
    return created


def _create_invoice(company, start, end, bookings, today):
    try:
        with transaction.atomic():
            invoice = Invoice.objects.create(
                number=_next_invoice_number(today.year), company=company, period_start=start, period_end=end,
                issued_on=today, due_on=today + timedelta(days=company.payment_terms_days),
                total_xaf=sum(b.total_xaf for b in bookings))
            InvoiceLine.objects.bulk_create(
                InvoiceLine(invoice=invoice, booking=b, description=_line_text(b), amount_xaf=b.total_xaf)
                for b in bookings)
            audit.record("invoice.issued", invoice,
                         after={"company": company.name, "total_xaf": invoice.total_xaf, "lines": len(bookings)})
    except IntegrityError:
        # Already invoiced (two runs at the same moment): the transaction, number included, is rolled back.
        log.warning("Invoice for %s %s–%s not created (already exists)", company.pk, start, end)
        return None
    return invoice


# ----------------------------------------------------------------- e-mails --
def _recipients(company):
    managers = (CompanyMember.objects.filter(company=company, role=CompanyMember.Role.MANAGER, is_active=True,
                                             user__is_active=True)
                .values_list("user__email", flat=True))
    return sorted({company.billing_email, *managers})


def _site_url():
    return (getattr(settings, "IBA_SITE_URL", "") or "").rstrip("/")


def _send(invoice, template, extra=None):
    context = {"i": invoice, "company": invoice.company,
               "invoice_url": _site_url() + reverse("billing:invoice", args=[invoice.number]),
               "pay_url": _site_url() + reverse("payments:pay_invoice", args=[invoice.number]), **(extra or {})}
    with translation.override(settings.LANGUAGE_CODE):
        subject = render_to_string(f"billing/emails/{template}_subject.txt", context).strip()
        body = render_to_string(f"billing/emails/{template}_body.txt", context)
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, _recipients(invoice.company))


def send_new_invoices():
    """E-mail every issued invoice not sent yet. A failure is logged and retried on the next run."""
    sent = 0
    for invoice in Invoice.objects.filter(sent_at__isnull=True).select_related("company"):
        try:
            _send(invoice, "invoice")
        except Exception:  # noqa: BLE001
            log.exception("Invoice %s not e-mailed", invoice.number)
            continue
        Invoice.objects.filter(pk=invoice.pk).update(sent_at=timezone.now())
        sent += 1
    return sent


def send_reminders(today=None):
    """3 days before the due date, then every 7 days while overdue."""
    today = today or timezone.localdate()
    sent = 0
    unpaid = Invoice.objects.exclude(status=Invoice.Status.PAID).filter(sent_at__isnull=False).select_related("company")
    for invoice in unpaid:
        if invoice.last_reminder_on == today:
            continue
        if invoice.due_on == today + timedelta(days=REMIND_DAYS_BEFORE_DUE):
            template = "reminder_due"
        elif invoice.due_on < today and (invoice.last_reminder_on is None or invoice.last_reminder_on < invoice.due_on
                                         or (today - invoice.last_reminder_on).days >= OVERDUE_REMINDER_EVERY_DAYS):
            template = "reminder_overdue"
        else:
            continue
        try:
            _send(invoice, template, {"days_late": (today - invoice.due_on).days})
        except Exception:  # noqa: BLE001
            log.exception("Reminder for invoice %s not e-mailed", invoice.number)
            continue
        Invoice.objects.filter(pk=invoice.pk).update(last_reminder_on=today)
        sent += 1
    return sent


def run_daily(today=None):
    invoices = generate_invoices(today)
    return {"invoices": len(invoices), "sent": send_new_invoices(), "reminders": send_reminders(today)}
