"""Online payments through a provider. Provider-independent: every provider goes through these functions.

start_online_payment()  create a PENDING payment + its ProviderTransaction, ask the provider for a page
handle_notification()   the provider calls us: check the signature, then refresh_transaction()
refresh_transaction()   ask the provider (server to server) and apply the answer:
                          SUCCESS with the exact amount -> services.confirm_payment() (idempotent)
                          SUCCESS but something is wrong -> payment flagged "to review" for IBA staff
                          FAILED -> payment FAILED (a visa application goes back to the customer)
reconcile_pending()     daily job: re-check forgotten attempts, abandon those pending for too long,
                        and catch late successes of abandoned ones (flagged "to review")

The customer's return from the provider's page NEVER confirms anything by itself.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from booking.models import Booking
from core import audit

from . import providers, services
from .models import IN_PROGRESS, Payment, ProviderEvent, ProviderTransaction

log = logging.getLogger(__name__)
TX = ProviderTransaction.Status


def _reference():
    return "IBA" + secrets.token_hex(10).upper()


def _subject_of(payment):
    return payment.booking or payment.invoice or payment.visa_application


def subject_url(payment):
    """Customer page of what was paid (booking, invoice or visa application)."""
    if payment.booking_id:
        return reverse("booking:detail", args=[payment.booking.pnr])
    if payment.invoice_id:
        return reverse("billing:invoice", args=[payment.invoice.number])
    return reverse("visas:application", args=[payment.visa_application.reference])


# An attempt is given up only after this long: the customer may still be on the provider's page.
ABANDON_AFTER = timedelta(minutes=15)


def settle_stale_attempts(subject):
    """Ask the provider about pending attempts of `subject`; give up those older than ABANDON_AFTER."""
    now = timezone.now()
    for old in subject.payments.filter(status=Payment.Status.PENDING).select_related("provider_tx"):
        tx = getattr(old, "provider_tx", None)
        if tx is not None:
            try:
                refresh_transaction(tx, abandon_if_pending=tx.created_at <= now - ABANDON_AFTER)
            except providers.ProviderError:
                log.warning("Provider %s not configured: attempt %s left as is", tx.provider, tx.reference)


def pending_attempt(subject):
    """The online attempt still running for `subject` (after asking the provider), or None."""
    settle_stale_attempts(subject)
    return (ProviderTransaction.objects.filter(payment__in=subject.payments.all(), status=TX.STARTED)
            .order_by("-created_at").first())


def _check_subject(subject, amount_xaf):
    """Same rules as a manual declaration, per kind of subject. Returns the payment fields."""
    from billing.models import Invoice
    from visas import services as visa_services
    from visas.models import VisaApplication
    if isinstance(subject, Booking):
        if subject.status != Booking.Status.PENDING or subject.expires_at <= timezone.now():
            raise services.PaymentError(_("Cette réservation ne peut plus être payée."))
        return {"booking": subject, "amount_xaf": subject.total_xaf}
    if isinstance(subject, Invoice):
        services._check_invoice_amount(subject, amount_xaf)
        return {"invoice": subject, "amount_xaf": amount_xaf}
    if isinstance(subject, VisaApplication):
        try:
            visa_services.check_ready_to_pay(subject)
        except visa_services.VisaError as exc:
            raise services.PaymentError(str(exc)) from None
        return {"visa_application": subject, "amount_xaf": subject.fee_xaf}
    raise services.PaymentError(_("Paiement impossible."))


def start_online_payment(subject, method, *, request, amount_xaf=None):
    """Return the provider URL to send the customer to. Raise services.PaymentError if not possible."""
    if not method.is_active or not method.is_online:
        raise services.PaymentError(_("Ce moyen de paiement n'est pas disponible."))
    try:
        provider = providers.get(method.provider)
    except providers.ProviderError:
        raise services.PaymentError(_("Le paiement en ligne est momentanément indisponible. Réessayez plus tard ou choisissez un autre moyen de paiement.")) from None  # noqa: E501
    settle_stale_attempts(subject)
    with transaction.atomic():
        subject = type(subject).objects.select_for_update().get(pk=subject.pk)
        fields = _check_subject(subject, amount_xaf)
        if subject.payments.filter(status__in=IN_PROGRESS).exists():
            raise services.PaymentError(_("Un paiement est déjà en cours de vérification pour cette réservation."))
        user = request.user if request.user.is_authenticated else None
        payment = Payment.objects.create(method=method, status=Payment.Status.PENDING, declared_by=user, **fields)
        tx = ProviderTransaction.objects.create(payment=payment, provider=provider.code, reference=_reference(),
                                                amount_xaf=payment.amount_xaf)
        if payment.visa_application_id:
            from visas import services as visa_services
            visa_services.on_payment_declared(subject)
        audit.record("payment.online_started", payment, request=request,
                     actor_label=None if user else audit.CUSTOMER,
                     after={"provider": provider.code, "reference": tx.reference, "amount_xaf": tx.amount_xaf})

    # Network call outside the database transaction.
    return_url = request.build_absolute_uri(reverse("payments:online_return", args=[tx.reference]))
    notify_url = request.build_absolute_uri(reverse("payments:notify", args=[provider.code]))
    try:
        result = provider.start(tx, return_url=return_url, notify_url=notify_url,
                                customer_email=user.email if user else "",
                                description=f"IBA {services.subject_label(payment)}")
    except providers.ProviderError as exc:
        ProviderEvent.objects.create(transaction=tx, provider=provider.code, kind=ProviderEvent.Kind.START,
                                     accepted=False, detail={"error": str(exc)[:300]})
        _fail(tx, _("Le prestataire de paiement n'a pas répondu."), raw="start_error")
        raise services.PaymentError(_("Le paiement en ligne est momentanément indisponible. Réessayez plus tard ou choisissez un autre moyen de paiement.")) from None  # noqa: E501
    ProviderTransaction.objects.filter(pk=tx.pk).update(checkout_url=result.checkout_url[:1000],
                                                        external_id=result.external_id or None)
    ProviderEvent.objects.create(transaction=tx, provider=provider.code, kind=ProviderEvent.Kind.START,
                                 detail={"external_id": result.external_id})
    return result.checkout_url


# ------------------------------------------------------------------ notifications
def handle_notification(code, request):
    """Provider → us. Returns the HTTP response the provider expects."""
    try:
        provider = providers.get(code)
    except providers.ProviderError:
        return providers.PaymentProvider({}).notification_response(False)
    try:
        note = provider.parse_notification(request)
    except providers.InvalidNotification as exc:
        ProviderEvent.objects.create(provider=code, kind=ProviderEvent.Kind.NOTIFICATION, accepted=False,
                                     detail={"error": str(exc)[:200]})
        log.warning("Rejected %s notification: %s", code, exc)
        return provider.notification_response(False)
    tx = None
    if note.reference:
        tx = ProviderTransaction.objects.filter(provider=code, reference=note.reference).first()
    if tx is None and note.external_id:
        tx = ProviderTransaction.objects.filter(provider=code, external_id=note.external_id).first()
    ProviderEvent.objects.create(transaction=tx, provider=code, kind=ProviderEvent.Kind.NOTIFICATION,
                                 accepted=tx is not None,
                                 detail={"reference": note.reference, "external_id": note.external_id})
    if tx is not None:
        refresh_transaction(tx)
    return provider.notification_response(True)


# ------------------------------------------------------------------ status
def refresh_transaction(tx, *, abandon_if_pending=False, request=None):
    """Ask the provider and apply its answer. Safe to call any number of times.

    An attempt WE gave up (EXPIRED) is still checked: if the customer paid late after all, the money is
    flagged for IBA instead of being ignored.
    """
    if tx.status not in (TX.STARTED, TX.EXPIRED):
        return tx                                                   # settled by the provider: nothing to do
    provider = providers.get(tx.provider)
    try:
        result = provider.fetch_status(tx)                          # network call, outside any lock
    except providers.ProviderError as exc:
        ProviderEvent.objects.create(transaction=tx, provider=tx.provider, kind=ProviderEvent.Kind.STATUS_CHECK,
                                     accepted=False, detail={"error": str(exc)[:300]})
        return tx
    with transaction.atomic():
        tx = ProviderTransaction.objects.select_for_update().select_related("payment").get(pk=tx.pk)
        ProviderEvent.objects.create(transaction=tx, provider=tx.provider, kind=ProviderEvent.Kind.STATUS_CHECK,
                                     detail={"status": result.status, "raw": result.raw_status[:60],
                                             "amount_xaf": result.amount_xaf, "currency": result.currency})
        tx.last_checked_at = timezone.now()
        tx.provider_status = result.raw_status[:60]
        if result.external_id and not tx.external_id:
            tx.external_id = result.external_id
        tx.save(update_fields=["last_checked_at", "provider_status", "external_id", "updated_at"])
        if tx.status == TX.EXPIRED:
            if result.status == providers.SUCCESS:
                _late_success(tx, result)
            return tx
        if tx.status != TX.STARTED:
            return tx                                               # settled by a concurrent call
        if result.status == providers.SUCCESS:
            _succeed(tx, result, request=request)
        elif result.status == providers.FAILED:
            _fail(tx, _("Le paiement en ligne n'a pas abouti."), raw=result.raw_status)
        elif abandon_if_pending:
            _fail(tx, _("Paiement en ligne abandonné."), raw="abandoned", tx_status=TX.EXPIRED)
    return tx


def _succeed(tx, result, *, request=None):
    payment = tx.payment
    problems = []
    if result.amount_xaf != tx.amount_xaf:
        problems.append(f"montant reçu {result.amount_xaf} ≠ attendu {tx.amount_xaf} XAF")
    if (result.currency or "XAF") != tx.currency:
        problems.append(f"devise {result.currency} ≠ {tx.currency}")
    tx.status = TX.SUCCESS
    tx.save(update_fields=["status", "updated_at"])
    if not problems:
        try:
            with transaction.atomic():
                services.confirm_payment(payment, request=request, note=f"Confirmé en ligne par {tx.provider}")
            return
        except services.PaymentError as exc:
            problems.append(str(exc))
    # Money taken but the site cannot apply it safely: a human decides (refund, rebook, confirm by hand).
    payment.refresh_from_db()
    payment.needs_review = True
    payment.review_note = "Paiement en ligne réussi chez le prestataire, mais : " + " ; ".join(problems)
    payment.save(update_fields=["needs_review", "review_note"])
    audit.record("payment.needs_review", payment, after={"reasons": problems, "provider": tx.provider})


def _late_success(tx, result):
    """Money received for an attempt we had given up: never lost, always shown to IBA staff."""
    tx.status = TX.SUCCESS
    tx.save(update_fields=["status", "updated_at"])
    payment = tx.payment
    payment.needs_review = True
    payment.review_note = (f"Paiement en ligne réussi APRÈS abandon de la tentative ({result.amount_xaf} XAF chez "
                           f"{tx.provider}) : vérifier puis confirmer à la main ou rembourser.")
    payment.save(update_fields=["needs_review", "review_note"])
    audit.record("payment.needs_review", payment, after={"reason": "late_success", "provider": tx.provider})


def _fail(tx, reason, *, raw="", tx_status=TX.FAILED):
    with transaction.atomic():
        tx = ProviderTransaction.objects.select_for_update().select_related("payment").get(pk=tx.pk)
        tx.status = tx_status
        tx.save(update_fields=["status", "updated_at"])
        payment = tx.payment
        if payment.status != Payment.Status.PENDING:
            return
        payment.status = Payment.Status.FAILED
        payment.decision_note = reason
        payment.decided_at = timezone.now()
        payment.save(update_fields=["status", "decision_note", "decided_at"])
        if payment.visa_application_id:
            from visas import services as visa_services
            visa_services.on_payment_rejected(payment.visa_application, reason)
        audit.record("payment.online_failed", payment, after={"provider": tx.provider, "raw": raw})


def reconcile_pending(now=None):
    """Daily job: re-check attempts the provider never notified; abandon those pending for too long."""
    now = now or timezone.now()
    timeout = timedelta(minutes=getattr(settings, "PAYMENT_PENDING_TIMEOUT_MINUTES", 120))
    checked = 0
    recent_abandoned = ProviderTransaction.objects.filter(status=TX.EXPIRED, created_at__gte=now - timedelta(days=2))
    for tx in recent_abandoned:                                     # catch late successes
        try:
            refresh_transaction(tx)
        except providers.ProviderError:
            pass
    for tx in ProviderTransaction.objects.filter(status=TX.STARTED, created_at__lte=now - timedelta(minutes=2)):
        try:
            refresh_transaction(tx, abandon_if_pending=tx.created_at <= now - timeout)
        except providers.ProviderError:
            log.warning("Provider %s not configured: attempt %s left as is", tx.provider, tx.reference)
        checked += 1
    return checked
