from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _

from booking.access import can_open
from booking.models import Booking
from core.permissions import customer_required, public

from . import services
from .forms import DeclareInvoicePaymentForm, DeclarePaymentForm
from .models import Payment, PaymentMethod


def _methods_for_display():
    language = translation.get_language()
    return [{"obj": m, "label": m.label(language), "instructions": m.instructions(language)}
            for m in PaymentMethod.objects.filter(is_active=True).exclude(kind=PaymentMethod.Kind.CASH)]


@public
def pay(request, pnr):
    """Customer: choose how to pay, see IBA's details, then declare the payment with its proof."""
    booking = get_object_or_404(Booking.objects.select_related("outbound__origin", "outbound__destination"),
                                pnr=pnr.upper())
    if not can_open(request, booking):
        return redirect(reverse("website:home") + "#reservation")
    detail = redirect("booking:detail", pnr=booking.pnr)
    if booking.status != Booking.Status.PENDING:
        return detail
    if booking.payments.filter(status=Payment.Status.DECLARED).exists():
        messages.info(request, _("Votre paiement est en cours de vérification par IBA."))
        return detail
    form = DeclarePaymentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            services.declare_payment(booking, data["method"], reference=data["reference"], proof=data["proof"],
                                     request=request)
        except services.PaymentError as exc:
            form.add_error(None, str(exc))
        else:
            thanks = _("Merci ! IBA vérifie votre paiement et vous confirme la réservation par e-mail.")
            messages.success(request, thanks)
            return detail
    return render(request, "payments/pay.html", {"b": booking, "form": form, "methods": _methods_for_display()})


@public
def receipt(request, pnr):
    """Printable receipt(s) of a paid booking, for the customer (same access rule as the booking page)."""
    booking = get_object_or_404(Booking.objects.select_related(
        "outbound__origin", "outbound__destination", "inbound__origin", "inbound__destination"), pnr=pnr.upper())
    if not can_open(request, booking):
        return redirect(reverse("website:home") + "#reservation")
    payments = list(booking.payments.filter(status=Payment.Status.CONFIRMED).select_related("method"))
    if not payments:
        return redirect("booking:detail", pnr=booking.pnr)
    language = translation.get_language()
    for p in payments:
        p.method_label = p.method.label(language)
    return render(request, "payments/receipt.html", {"b": booking, "payments": payments})


@customer_required
def pay_invoice(request, number):
    """A company manager declares a payment (full or partial) of one of the company's invoices."""
    from billing.models import Invoice
    from billing.views import _managed_company
    company = _managed_company(request.user)
    invoice = get_object_or_404(Invoice, number=number, company=company)
    back = redirect("billing:invoice", number=invoice.number)
    if invoice.status == Invoice.Status.PAID:
        return back
    if invoice.payments.filter(status=Payment.Status.DECLARED).exists():
        messages.info(request, _("Un paiement de cette facture est déjà en cours de vérification."))
        return redirect("billing:invoices")
    form = DeclareInvoicePaymentForm(request.POST or None, request.FILES or None,
                                     initial={"amount_xaf": invoice.remaining_xaf})
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            services.declare_invoice_payment(invoice, data["method"], data["amount_xaf"], reference=data["reference"],
                                             proof=data["proof"], request=request)
        except services.PaymentError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, _("Merci ! IBA vérifie votre paiement et vous confirme sa réception par e-mail."))
            return redirect("billing:invoices")
    return render(request, "payments/pay_invoice.html", {"i": invoice, "form": form, "methods": _methods_for_display()})
