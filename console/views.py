"""IBA staff console. Every view declares the staff roles allowed (core.permissions)."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from billing.models import Invoice
from booking.models import Booking
from booking.services import BookingError
from booking.tickets import attach_ticket
from core import audit
from core.permissions import ACCOUNTING, ADMINISTRATOR, staff_required, staff_roles
from core.storage import private_file_response
from payments import services as payment_services
from payments.forms import ConfirmForm, CounterInvoicePaymentForm, CounterPaymentForm, RejectForm
from payments.models import Payment
from travel import services as travel_services

from .forms import TicketForm

MONEY_ROLES = (ACCOUNTING, ADMINISTRATOR)   # who may confirm, refuse or take a payment


def _can_handle_money(user):
    return bool(staff_roles(user) & set(MONEY_ROLES))


@staff_required()
def dashboard(request):
    return render(request, "console/dashboard.html", {
        "section": "dashboard",
        "to_check": Payment.objects.filter(status=Payment.Status.DECLARED).count(),
        "to_review": Payment.objects.filter(needs_review=True).count(),
        "pending_bookings": Booking.objects.filter(status=Booking.Status.PENDING).count(),
    })


@staff_required()
def payments(request):
    status = request.GET.get("statut", Payment.Status.DECLARED)
    if status not in Payment.Status.values and status not in ("tous", "examiner"):
        status = Payment.Status.DECLARED
    qs = Payment.objects.select_related("booking", "invoice__company", "method", "decided_by").order_by(
        "-declared_at")
    if status == "examiner":
        qs = qs.filter(needs_review=True).order_by("declared_at")
    elif status != "tous":
        qs = qs.filter(status=status)
    if status == Payment.Status.DECLARED:
        qs = qs.order_by("declared_at")        # oldest first: first come, first checked
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "console/payments.html", {
        "section": "payments",
        "page": page, "status": status, "statuses": Payment.Status.choices})


@staff_required()
def payment_detail(request, pk):
    payment = get_object_or_404(Payment.objects.select_related(
        "booking__outbound__origin", "booking__outbound__destination", "invoice__company",
        "visa_application__rule__country", "visa_application__customer", "method", "declared_by", "decided_by"), pk=pk)
    tx = getattr(payment, "provider_tx", None)
    return render(request, "console/payment_detail.html", {
        "section": "payments",
        "p": payment, "b": payment.booking, "i": payment.invoice, "v": payment.visa_application,
        "can_decide": _can_handle_money(request.user),
        "confirm_form": ConfirmForm(), "reject_form": RejectForm(),
        "tx": tx, "events": tx.events.all()[:20] if tx else [],
    })


@staff_required()
def payment_proof(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    if not payment.proof:
        return redirect("console:payment_detail", pk=pk)
    return private_file_response(payment.proof)


@staff_required(*MONEY_ROLES)
def payment_confirm(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    if request.method == "POST":
        form = ConfirmForm(request.POST)
        if form.is_valid():
            try:
                payment = payment_services.confirm_payment(payment, request=request, note=form.cleaned_data["note"])
            except payment_services.PaymentError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, f"Paiement confirmé — reçu {payment.receipt_number}.")
    return redirect("console:payment_detail", pk=payment.pk)


@staff_required(*MONEY_ROLES)
def payment_reject(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    if request.method == "POST":
        form = RejectForm(request.POST)
        if form.is_valid():
            try:
                payment_services.reject_payment(payment, reason=form.cleaned_data["reason"], request=request)
            except payment_services.PaymentError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, "Paiement refusé. Le client voit le motif sur sa réservation.")
        else:
            messages.error(request, "Indiquez le motif du refus.")
    return redirect("console:payment_detail", pk=payment.pk)


@staff_required()
def booking_search(request):
    pnr = request.GET.get("pnr", "").strip().upper()
    if pnr:
        if Booking.objects.filter(pnr=pnr).exists():
            return redirect("console:booking_detail", pnr=pnr)
        messages.error(request, f"Aucune réservation {pnr}.")
    return render(request, "console/booking_search.html", {"pnr": pnr, "section": "bookings"})


@staff_required()
def booking_detail(request, pnr):
    booking = get_object_or_404(Booking.objects.select_related(
        "outbound__origin", "outbound__destination", "inbound__origin", "inbound__destination",
        "customer", "company"), pnr=pnr.upper())
    can_take = _can_handle_money(request.user) and booking.status == Booking.Status.PENDING
    form = CounterPaymentForm(request.POST or None)
    if request.method == "POST":
        if not can_take:
            messages.error(request, "Action non autorisée pour cette réservation.")
        elif form.is_valid():
            try:
                payment = payment_services.record_counter_payment(
                    booking, form.cleaned_data["method"], reference=form.cleaned_data["reference"],
                    note=form.cleaned_data["note"], request=request)
            except payment_services.PaymentError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, f"Paiement encaissé — reçu {payment.receipt_number}.")
                return redirect("console:booking_detail", pnr=booking.pnr)
    return render(request, "console/booking_detail.html", {
        "section": "bookings",
        "b": booking, "payments": booking.payments.select_related("method", "decided_by"),
        "can_take": can_take, "form": form, "ticket_form": TicketForm(),
        "notebook": travel_services.notebook(booking) if booking.status in ("PENDING", "CONFIRMED") else None,
    })


@staff_required()
def booking_ticket(request, pnr):
    """Any staff member (agents issue tickets) attaches the e-ticket of a paid booking."""
    booking = get_object_or_404(Booking, pnr=pnr.upper())
    form = TicketForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            attach_ticket(booking, form.cleaned_data["ticket"], request=request)
        except BookingError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Billet enregistré. Le client est prévenu par e-mail.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect("console:booking_detail", pnr=booking.pnr)


@staff_required()
def booking_ticket_file(request, pnr):
    booking = get_object_or_404(Booking, pnr=pnr.upper())
    if not booking.ticket_file:
        return redirect("console:booking_detail", pnr=booking.pnr)
    return private_file_response(booking.ticket_file)



@staff_required()
def invoices(request):
    status = request.GET.get("statut", "impayees")
    qs = Invoice.objects.select_related("company").order_by("due_on", "number")
    if status == "impayees":
        qs = qs.exclude(status=Invoice.Status.PAID)
    elif status in Invoice.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "console/invoices.html", {"section": "invoices", "page": page, "status": status,
                                                     "statuses": Invoice.Status.choices})


@staff_required()
def invoice_detail(request, number):
    invoice = get_object_or_404(Invoice.objects.select_related("company"), number=number)
    can_take = _can_handle_money(request.user) and invoice.status != Invoice.Status.PAID
    form = CounterInvoicePaymentForm(request.POST or None, initial={"amount_xaf": invoice.remaining_xaf})
    if request.method == "POST":
        if not can_take:
            messages.error(request, "Action non autorisée pour cette facture.")
        elif form.is_valid():
            data = form.cleaned_data
            try:
                payment = payment_services.record_counter_invoice_payment(
                    invoice, data["method"], data["amount_xaf"], reference=data["reference"], note=data["note"],
                    request=request)
            except payment_services.PaymentError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, f"Paiement enregistré — reçu {payment.receipt_number}.")
                return redirect("console:invoice_detail", number=invoice.number)
    return render(request, "console/invoice_detail.html", {
        "section": "invoices", "i": invoice, "lines": invoice.lines.select_related("booking"),
        "payments": invoice.payments.select_related("method", "decided_by"), "can_take": can_take, "form": form,
    })



@staff_required()
def passenger_scan(request, pnr, passenger_id, kind):
    """A passport or visa scan sent by the customer (staff only; files deleted 30 days after the trip)."""
    from travel.models import TravelDocuments
    docs = get_object_or_404(TravelDocuments, passenger_id=passenger_id, passenger__booking__pnr=pnr.upper())
    field = docs.passport_scan if kind == "passeport" else docs.visa_scan if kind == "visa" else None
    if not field:
        return redirect("console:booking_detail", pnr=pnr.upper())
    audit.record("travel.scan_viewed", docs, request=request, after={"kind": kind})
    return private_file_response(field)


# --------------------------------------------------------------------- visas --
VISA_QUEUE = ("PAYMENT", "SUBMITTED", "DOCS_REQUESTED", "FILED")


@staff_required()
def visas(request):
    from visas.models import VisaApplication
    status = request.GET.get("statut", "en-cours")
    qs = VisaApplication.objects.select_related("rule__country", "customer").order_by("updated_at")
    if status == "en-cours":
        qs = qs.filter(status__in=VISA_QUEUE)
    elif status in VisaApplication.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "console/visas.html", {"section": "visas", "page": page, "status": status,
                                                  "statuses": VisaApplication.Status.choices})


@staff_required()
def visa_detail(request, reference):
    from visas import services as visa_services
    from visas.models import VisaApplication
    app = get_object_or_404(VisaApplication.objects.select_related("rule__country", "customer", "booking"),
                            reference=reference)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "note":
            app.staff_note = request.POST.get("staff_note", "")[:5000]
            app.save(update_fields=["staff_note", "updated_at"])
            messages.success(request, "Note interne enregistrée.")
        else:
            targets = {"docs": "DOCS_REQUESTED", "filed": "FILED", "granted": "GRANTED", "refused": "REFUSED"}
            uploaded = request.FILES.get("visa_file")
            if uploaded:
                from django.core.exceptions import ValidationError

                from core.storage import validate_upload
                try:
                    validate_upload(uploaded)
                except ValidationError as exc:
                    messages.error(request, " ".join(exc.messages))
                    return redirect("console:visa_detail", reference=app.reference)
            try:
                visa_services.change_status(app, targets.get(action, ""), message=request.POST.get("message", ""),
                                            visa_file=uploaded, request=request)
            except visa_services.VisaError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, "Statut mis à jour. Le client est prévenu par e-mail.")
        return redirect("console:visa_detail", reference=app.reference)
    return render(request, "console/visa_detail.html", {
        "section": "visas", "a": app, "documents": app.documents.all(),
        "missing": visa_services.missing_documents(app),
        "payments": app.payments.select_related("method", "decided_by"),
    })


@staff_required()
def visa_file(request, reference, document_id=None):
    from visas.models import VisaApplication
    app = get_object_or_404(VisaApplication, reference=reference)
    field = get_object_or_404(app.documents, pk=document_id).file if document_id else app.visa_file
    if not field:
        return redirect("console:visa_detail", reference=reference)
    audit.record("visa.file_viewed", app, request=request, after={"document": document_id})
    return private_file_response(field)



@staff_required(*MONEY_ROLES)
def payment_resolve(request, pk):
    """Close a "to review" case after handling it outside the site (refund, rebooking…). Note required."""
    payment = get_object_or_404(Payment, pk=pk)
    note = request.POST.get("note", "").strip()
    if not note:
        messages.error(request, "Expliquez ce qui a été fait (remboursement, nouvelle réservation…).")
    elif payment.needs_review:
        payment.needs_review = False
        payment.review_note = (payment.review_note + "\n— Traité : " + note)[:5000]
        payment.save(update_fields=["needs_review", "review_note"])
        audit.record("payment.review_closed", payment, request=request, after={"note": note[:500]})
        messages.success(request, "Cas marqué comme traité.")
    return redirect("console:payment_detail", pk=payment.pk)
