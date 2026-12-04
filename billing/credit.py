"""Company credit: how much a company owes, and whether a new booking fits under its credit limit."""
from django.db.models import Sum

from booking.models import Booking

from .models import Invoice


def open_balance(company):
    """XAF the company owes: credit bookings not invoiced yet + the unpaid part of its invoices."""
    uninvoiced = (Booking.objects.filter(company=company, payment_mode=Booking.PaymentMode.CREDIT,
                                         status=Booking.Status.CONFIRMED, invoice_line__isnull=True)
                  .aggregate(s=Sum("total_xaf"))["s"] or 0)
    unpaid = 0
    for invoice in Invoice.objects.filter(company=company).exclude(status=Invoice.Status.PAID):
        unpaid += invoice.remaining_xaf
    return uninvoiced + unpaid


def available_credit(company):
    if not company.is_active or company.credit_limit_xaf <= 0:
        return 0
    return max(company.credit_limit_xaf - open_balance(company), 0)


def fits(company, amount_xaf):
    return company.is_active and company.credit_limit_xaf > 0 and amount_xaf <= available_credit(company)
