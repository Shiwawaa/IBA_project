from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from booking.access import can_open, remember
from booking.models import Booking
from core.permissions import customer_required, public

from . import online, providers, services
from .forms import DeclareInvoicePaymentForm, DeclarePaymentForm
from .models import Payment, PaymentMethod, ProviderTransaction


def _methods_for_display():
    language = translation.get_language()
    return [{"obj": m, "label": m.label(language), "instructions": m.instructions(language), "online": m.is_online}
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
    running = online.pending_attempt(booking)
    if booking.payments.filter(status=Payment.Status.DECLARED).exists():
        messages.info(request, _("Votre paiement est en cours de vérification par IBA."))
        return detail
    form = DeclarePaymentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid() and not running:
        data = form.cleaned_data
        try:
            if data["method"].is_online:
                return redirect(online.start_online_payment(booking, data["method"], request=request))
            services.declare_payment(booking, data["method"], reference=data["reference"], proof=data["proof"],
                                     request=request)
        except services.PaymentError as exc:
            form.add_error(None, str(exc))
        else:
            thanks = _("Merci ! IBA vérifie votre paiement et vous confirme la réservation par e-mail.")
            messages.success(request, thanks)
            return detail
    return render(request, "payments/pay.html", {"b": booking, "form": form, "methods": _methods_for_display(),
                                                 "running": running})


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
    running = online.pending_attempt(invoice)
    if invoice.payments.filter(status=Payment.Status.DECLARED).exists():
        messages.info(request, _("Un paiement de cette facture est déjà en cours de vérification."))
        return redirect("billing:invoices")
    form = DeclareInvoicePaymentForm(request.POST or None, request.FILES or None,
                                     initial={"amount_xaf": invoice.remaining_xaf})
    if request.method == "POST" and form.is_valid() and not running:
        data = form.cleaned_data
        try:
            if data["method"].is_online:
                return redirect(online.start_online_payment(invoice, data["method"], request=request,
                                                            amount_xaf=data["amount_xaf"]))
            services.declare_invoice_payment(invoice, data["method"], data["amount_xaf"], reference=data["reference"],
                                             proof=data["proof"], request=request)
        except services.PaymentError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, _("Merci ! IBA vérifie votre paiement et vous confirme sa réception par e-mail."))
            return redirect("billing:invoices")
    return render(request, "payments/pay_invoice.html", {"i": invoice, "form": form, "methods": _methods_for_display(),
                                                         "running": running})


# ------------------------------------------------------------- online providers
@public
@csrf_exempt     # called by the provider's servers; authenticity = provider signature + status query
@require_POST
def notify(request, code):
    return online.handle_notification(code, request)


@public
def online_return(request, reference):
    """The customer comes back from the provider's page. This NEVER confirms anything by itself:
    we ask the provider (server to server) and show the result."""
    tx = get_object_or_404(ProviderTransaction.objects.select_related(
        "payment__booking", "payment__invoice", "payment__visa_application"), reference=reference)
    try:
        online.refresh_transaction(tx, request=request)
    except providers.ProviderError:
        pass                                              # provider no longer configured: show what we know
    payment = Payment.objects.get(pk=tx.payment_id)
    if payment.status == Payment.Status.CONFIRMED:
        messages.success(request, _("Paiement reçu : merci ! Votre reçu est disponible."))
    elif payment.status == Payment.Status.FAILED:
        messages.error(request, _("Le paiement en ligne n'a pas abouti. Vous pouvez réessayer ou choisir un autre moyen de paiement."))
    elif payment.needs_review:
        messages.info(request, _("Paiement reçu : IBA le vérifie et vous contacte rapidement."))
    else:
        messages.info(request, _("Votre paiement est en cours de confirmation par le prestataire. Rechargez la page dans quelques instants."))
    if payment.booking_id:
        remember(request, payment.booking.pnr)            # the payer may open the booking page
    return redirect(online.subject_url(payment))


@public
def test_provider_page(request, reference):
    """Simulated hosted payment page of the "test" provider (development only)."""
    if "test" not in providers.configured_codes():
        raise Http404
    tx = get_object_or_404(ProviderTransaction, reference=reference, provider="test")
    provider = providers.get("test")
    if request.method == "POST":
        outcome = providers.SUCCESS if request.POST.get("outcome") == "pay" else providers.FAILED
        provider.settle(tx.reference, outcome, tx.amount_xaf)
        online.refresh_transaction(tx)                    # what the provider's notification would trigger
        return redirect("payments:online_return", reference=tx.reference)
    return render(request, "payments/test_provider.html", {"tx": tx})
