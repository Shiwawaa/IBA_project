"""The only code that creates or changes a payment. Every function is atomic and audited.

declare_payment  customer says "I paid" (reference + proof)  -> DECLARED; the booking's hold is paused
confirm_payment  staff checked the money arrived              -> CONFIRMED, receipt number, booking paid
reject_payment   staff did not find the money (reason)        -> REJECTED; the hold resumes with extra time

declare_invoice_payment / record_counter_invoice_payment: the same for a company invoice, which may be
paid in several instalments (each at most what remains due); the invoice becomes PARTIAL, then PAID.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from booking import services as booking_services
from booking.models import Booking
from core import audit

from .emails import send_payment_decision
from .models import IN_PROGRESS, Payment, ReceiptCounter

EXTRA_TIME_AFTER_REJECTION = timedelta(hours=2)


class PaymentError(Exception):
    """Message safe to show to the user."""


def subject_label(payment):
    """What a payment is for, in a few words (provider descriptions, logs)."""
    if payment.booking_id:
        return f"réservation {payment.booking.pnr}"
    if payment.invoice_id:
        return f"facture {payment.invoice.number}"
    return f"demande de visa {payment.visa_application.reference}"


def _before(payment):
    """Status before the decision, for the audit log (declared by the customer, or online pending)."""
    return {"status": getattr(payment, "previous_status", Payment.Status.DECLARED)}


def _user(request):
    user = getattr(request, "user", None)
    return user if user is not None and user.is_authenticated else None


def declare_payment(booking, method, *, reference="", proof=None, request=None):
    """Record the customer's declaration. The amount is always the booking total (no partial payment)."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        if booking.status != Booking.Status.PENDING or booking.expires_at <= timezone.now():
            raise PaymentError(_("Cette réservation ne peut plus être payée."))
        if not method.is_active:
            raise PaymentError(_("Ce moyen de paiement n'est pas disponible."))
        if booking.payments.filter(status__in=IN_PROGRESS).exists():
            raise PaymentError(_("Un paiement est déjà en cours de vérification pour cette réservation."))
        reference = (reference or "").strip()
        if method.requires_proof and not proof:
            raise PaymentError(_("Joignez la preuve du paiement (capture, reçu ou avis de virement)."))
        if method.requires_proof and not reference:
            raise PaymentError(_("Indiquez la référence de la transaction."))
        payment = Payment(booking=booking, method=method, amount_xaf=booking.total_xaf,
                          payer_reference=reference[:80], declared_by=_user(request))
        if proof:
            payment.proof = proof
        payment.save()
        audit.record("payment.declared", payment, request=request,
                     actor_label=None if _user(request) else audit.CUSTOMER,
                     after={"booking": booking.pnr, "method": method.kind, "amount_xaf": payment.amount_xaf})
    return payment


def _next_receipt_number(now):
    """Gap-free per year: the counter row stays locked until the confirming transaction ends."""
    year = timezone.localtime(now).year
    ReceiptCounter.objects.get_or_create(year=year)
    counter = ReceiptCounter.objects.select_for_update().get(year=year)
    counter.last += 1
    counter.save(update_fields=["last"])
    return f"RC-{year}-{counter.last:06d}"


def confirm_payment(payment, *, request=None, note=""):
    """Staff confirm the money arrived. Calling it twice changes nothing the second time."""
    with transaction.atomic():
        # No select_related here: PostgreSQL cannot lock a row joined to an optional (nullable) relation.
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status == Payment.Status.CONFIRMED:
            return payment                                   # idempotent
        if payment.status not in IN_PROGRESS:
            raise PaymentError(_("Ce paiement a déjà été refusé."))
        payment.previous_status = payment.status             # for the audit log below
        if payment.invoice_id:
            return _confirm_invoice_payment(payment, request=request, note=note)
        if payment.visa_application_id:
            return _confirm_visa_payment(payment, request=request, note=note)
        booking = Booking.objects.select_for_update().get(pk=payment.booking_id)
        if booking.status != Booking.Status.PENDING:
            raise PaymentError(_("La réservation n'est plus en attente de paiement (%(status)s) : contactez le client avant toute décision.")  # noqa: E501 (msgid on one line)
                               % {"status": booking.status_label})
        now = timezone.now()
        payment.status = Payment.Status.CONFIRMED
        payment.decided_by = _user(request)
        payment.decided_at = now
        payment.decision_note = (note or "").strip()
        payment.receipt_number = _next_receipt_number(now)
        payment.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "receipt_number"])
        booking_services.mark_paid(booking, request=request)
        audit.record("payment.confirmed", payment, request=request,
                     before=_before(payment),
                     after={"status": "CONFIRMED", "receipt": payment.receipt_number,
                            "amount_xaf": payment.amount_xaf, "booking": booking.pnr})
        transaction.on_commit(lambda: send_payment_decision(payment, request))
    return payment


def reject_payment(payment, *, reason, request=None):
    """Staff did not find the money. The reason is shown to the customer; the hold resumes."""
    reason = (reason or "").strip()
    if not reason:
        raise PaymentError(_("Indiquez le motif du refus : il sera communiqué au client."))
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status != Payment.Status.DECLARED:
            raise PaymentError(_("Ce paiement a déjà été traité."))
        if payment.invoice_id:
            return _reject_invoice_payment(payment, reason=reason, request=request)
        if payment.visa_application_id:
            return _reject_visa_payment(payment, reason=reason, request=request)
        booking = Booking.objects.select_for_update().get(pk=payment.booking_id)
        payment.status = Payment.Status.REJECTED
        payment.decided_by = _user(request)
        payment.decided_at = timezone.now()
        payment.decision_note = reason
        payment.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])
        if booking.status == Booking.Status.PENDING:
            # The hold was paused during the check: give the customer a little time to pay correctly,
            # without going past the sales cutoff before departure.
            latest = booking.outbound.departure - booking_services.MIN_LEAD
            new_expiry = min(max(booking.expires_at, payment.decided_at + EXTRA_TIME_AFTER_REJECTION), latest)
            if new_expiry != booking.expires_at:
                booking.expires_at = new_expiry
                booking.save(update_fields=["expires_at"])
        audit.record("payment.rejected", payment, request=request, before=_before(payment),
                     after={"status": "REJECTED", "reason": reason, "booking": booking.pnr})
        transaction.on_commit(lambda: send_payment_decision(payment, request))
    return payment


def record_counter_payment(booking, method, *, reference="", request=None, note=""):
    """Staff took the payment at the agency (cash, cheque handed over…): declared and confirmed at once."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        if booking.status != Booking.Status.PENDING:
            raise PaymentError(_("Cette réservation ne peut plus être payée."))
        if booking.payments.filter(status__in=IN_PROGRESS).exists():
            raise PaymentError(_("Un paiement est déjà en cours de vérification pour cette réservation."))
        payment = Payment.objects.create(booking=booking, method=method, amount_xaf=booking.total_xaf,
                                         payer_reference=(reference or "").strip()[:80], declared_by=_user(request))
        audit.record("payment.declared", payment, request=request,
                     after={"booking": booking.pnr, "method": method.kind, "amount_xaf": payment.amount_xaf,
                            "at_counter": True})
        return confirm_payment(payment, request=request, note=note)


# ------------------------------------------------------------------ invoices --
def _locked_invoice(invoice):
    from billing.models import Invoice
    return Invoice.objects.select_for_update().select_related("company").get(pk=invoice.pk)


def _check_invoice_amount(invoice, amount):
    if invoice.status == invoice.Status.PAID:
        raise PaymentError(_("Cette facture est déjà payée."))
    if not isinstance(amount, int) or amount <= 0:
        raise PaymentError(_("Indiquez un montant en francs CFA."))
    if amount > invoice.remaining_xaf:
        raise PaymentError(_("Le montant dépasse ce qui reste à payer sur la facture (%(amount)s XAF).")
                           % {"amount": invoice.remaining_xaf})


def declare_invoice_payment(invoice, method, amount_xaf, *, reference="", proof=None, request=None):
    """A company declares a payment of (part of) an invoice. Staff then confirm or refuse it."""
    with transaction.atomic():
        invoice = _locked_invoice(invoice)
        _check_invoice_amount(invoice, amount_xaf)
        if not method.is_active or method.kind == method.Kind.CASH:
            raise PaymentError(_("Ce moyen de paiement n'est pas disponible."))
        if invoice.payments.filter(status__in=IN_PROGRESS).exists():
            raise PaymentError(_("Un paiement de cette facture est déjà en cours de vérification."))
        reference = (reference or "").strip()
        if method.requires_proof and not proof:
            raise PaymentError(_("Joignez la preuve du paiement (capture, reçu ou avis de virement)."))
        if method.requires_proof and not reference:
            raise PaymentError(_("Indiquez la référence de la transaction."))
        payment = Payment(invoice=invoice, method=method, amount_xaf=amount_xaf, payer_reference=reference[:80],
                          declared_by=_user(request))
        if proof:
            payment.proof = proof
        payment.save()
        audit.record("payment.declared", payment, request=request,
                     after={"invoice": invoice.number, "method": method.kind, "amount_xaf": amount_xaf})
    return payment


def _confirm_invoice_payment(payment, *, request, note):
    """Runs inside confirm_payment's transaction, the payment row already locked."""
    invoice = _locked_invoice(payment.invoice)
    _check_invoice_amount(invoice, payment.amount_xaf)       # remaining counts confirmed payments only
    now = timezone.now()
    payment.status = Payment.Status.CONFIRMED
    payment.decided_by = _user(request)
    payment.decided_at = now
    payment.decision_note = (note or "").strip()
    payment.receipt_number = _next_receipt_number(now)
    payment.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "receipt_number"])
    before = invoice.status
    invoice.status = invoice.Status.PAID if invoice.remaining_xaf == 0 else invoice.Status.PARTIAL
    invoice.save(update_fields=["status"])
    audit.record("payment.confirmed", payment, request=request, before=_before(payment),
                 after={"status": "CONFIRMED", "receipt": payment.receipt_number, "amount_xaf": payment.amount_xaf,
                        "invoice": invoice.number, "invoice_status": f"{before} -> {invoice.status}"})
    transaction.on_commit(lambda: send_payment_decision(payment, request))
    return payment


def _reject_invoice_payment(payment, *, reason, request):
    """Runs inside reject_payment's transaction, the payment row already locked."""
    payment.status = Payment.Status.REJECTED
    payment.decided_by = _user(request)
    payment.decided_at = timezone.now()
    payment.decision_note = reason
    payment.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])
    audit.record("payment.rejected", payment, request=request, before=_before(payment),
                 after={"status": "REJECTED", "reason": reason, "invoice": payment.invoice.number})
    transaction.on_commit(lambda: send_payment_decision(payment, request))
    return payment


def record_counter_invoice_payment(invoice, method, amount_xaf, *, reference="", request=None, note=""):
    """Staff received (part of) an invoice payment directly (cheque handed over, cash, transfer seen)."""
    with transaction.atomic():
        invoice = _locked_invoice(invoice)
        _check_invoice_amount(invoice, amount_xaf)
        if invoice.payments.filter(status__in=IN_PROGRESS).exists():
            raise PaymentError(_("Un paiement de cette facture est déjà en cours de vérification."))
        payment = Payment.objects.create(invoice=invoice, method=method, amount_xaf=amount_xaf,
                                         payer_reference=(reference or "").strip()[:80], declared_by=_user(request))
        audit.record("payment.declared", payment, request=request,
                     after={"invoice": invoice.number, "method": method.kind, "amount_xaf": amount_xaf,
                            "at_counter": True})
        return confirm_payment(payment, request=request, note=note)


# --------------------------------------------------------------------- visas --
def declare_visa_payment(app, method, *, reference="", proof=None, request=None):
    """The customer paid the IBA fee of a complete visa application (non-refundable, accepted beforehand)."""
    from visas import services as visa_services
    from visas.models import VisaApplication
    with transaction.atomic():
        app = VisaApplication.objects.select_for_update().get(pk=app.pk)
        try:
            visa_services.check_ready_to_pay(app)
        except visa_services.VisaError as exc:
            raise PaymentError(str(exc)) from None
        if not method.is_active or method.kind == method.Kind.CASH:
            raise PaymentError(_("Ce moyen de paiement n'est pas disponible."))
        reference = (reference or "").strip()
        if method.requires_proof and not proof:
            raise PaymentError(_("Joignez la preuve du paiement (capture, reçu ou avis de virement)."))
        if method.requires_proof and not reference:
            raise PaymentError(_("Indiquez la référence de la transaction."))
        payment = Payment(visa_application=app, method=method, amount_xaf=app.fee_xaf, payer_reference=reference[:80],
                          declared_by=_user(request))
        if proof:
            payment.proof = proof
        payment.save()
        visa_services.on_payment_declared(app)
        audit.record("payment.declared", payment, request=request,
                     after={"visa": app.reference, "method": method.kind, "amount_xaf": app.fee_xaf})
    return payment


def _confirm_visa_payment(payment, *, request, note):
    """Runs inside confirm_payment's transaction, the payment row already locked."""
    from visas import services as visa_services
    from visas.models import VisaApplication
    app = VisaApplication.objects.select_for_update().get(pk=payment.visa_application_id)
    if app.status != VisaApplication.Status.PAYMENT:
        raise PaymentError(_("Cette demande de visa n'attend pas de paiement."))
    now = timezone.now()
    payment.status = Payment.Status.CONFIRMED
    payment.decided_by = _user(request)
    payment.decided_at = now
    payment.decision_note = (note or "").strip()
    payment.receipt_number = _next_receipt_number(now)
    payment.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "receipt_number"])
    audit.record("payment.confirmed", payment, request=request, before=_before(payment),
                 after={"status": "CONFIRMED", "receipt": payment.receipt_number, "amount_xaf": payment.amount_xaf,
                        "visa": app.reference})
    visa_services.on_payment_confirmed(app, request=request)
    return payment


def _reject_visa_payment(payment, *, reason, request):
    """Runs inside reject_payment's transaction, the payment row already locked."""
    from visas import services as visa_services
    from visas.models import VisaApplication
    app = VisaApplication.objects.select_for_update().get(pk=payment.visa_application_id)
    payment.status = Payment.Status.REJECTED
    payment.decided_by = _user(request)
    payment.decided_at = timezone.now()
    payment.decision_note = reason
    payment.save(update_fields=["status", "decided_by", "decided_at", "decision_note"])
    audit.record("payment.rejected", payment, request=request, before=_before(payment),
                 after={"status": "REJECTED", "reason": reason, "visa": app.reference})
    if app.status == VisaApplication.Status.PAYMENT:
        visa_services.on_payment_rejected(app, reason, request=request)
    transaction.on_commit(lambda: send_payment_decision(payment, request))
    return payment
