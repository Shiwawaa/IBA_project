from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.test import RequestFactory, override_settings
from django.urls import reverse
from django.utils import timezone

from booking import services as booking_services
from booking.models import Booking
from booking.tests import PAX, make_flights
from core.models import AuditLog

from . import online, providers, services
from .models import Payment, PaymentMethod, ProviderEvent, ProviderTransaction
from .tests import PrivateFilesTestCase


class OnlineTestCase(PrivateFilesTestCase):
    def setUp(self):
        super().setUp()
        self.out, _back = make_flights(seats=5)
        self.booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email="a@b.cm", phone="+237600000000")
        self.method = PaymentMethod.objects.get(kind="OM")
        self.method.provider, self.method.is_active = "test", True
        self.method.save()
        self.provider = providers.get("test")

    def request(self):
        req = RequestFactory().post("/")
        req.user = AnonymousUser()
        return req

    def start(self, subject=None, **kw):
        return online.start_online_payment(subject or self.booking, self.method, request=self.request(), **kw)

    def tx(self):
        return ProviderTransaction.objects.get()

    def notify(self, body=None, signature=None):
        tx = self.tx()
        good_body, good_sig = self.provider.signed_notification(tx.reference)
        return self.client.post(reverse("payments:notify", args=["test"]), data=body or good_body,
                                content_type="application/json",
                                HTTP_X_TEST_SIGNATURE=signature if signature is not None else good_sig)


class StartTests(OnlineTestCase):
    def test_start_creates_a_pending_payment_and_sends_to_the_provider(self):
        url = self.start()
        payment = Payment.objects.get()
        self.assertEqual((payment.status, payment.amount_xaf), ("PENDING", self.booking.total_xaf))
        self.assertEqual(url, reverse("payments:test_provider_page", args=[self.tx().reference]))
        self.assertTrue(ProviderEvent.objects.filter(kind="START").exists())

    def test_unconfigured_provider_is_refused(self):
        with override_settings(PAYMENT_PROVIDERS={"manual": {}}), self.assertRaises(services.PaymentError):
            self.start()
        self.assertEqual(Payment.objects.count(), 0)

    def test_method_validation_knows_the_providers(self):
        self.method.provider = "inconnu"
        with self.assertRaises(ValidationError):
            self.method.full_clean()
        with override_settings(PAYMENT_PROVIDERS={"manual": {}}):
            self.method.provider = "test"
            with self.assertRaises(ValidationError):
                self.method.full_clean()


class ConfirmationTests(OnlineTestCase):
    def test_signed_notification_confirms_once_even_if_replayed(self):
        self.start()
        self.provider.settle(self.tx().reference, providers.SUCCESS, self.booking.total_xaf)
        for _ in range(3):
            self.assertEqual(self.notify().status_code, 200)
        payment = Payment.objects.get()
        self.booking.refresh_from_db()
        self.assertEqual((payment.status, self.booking.status), ("CONFIRMED", "CONFIRMED"))
        self.assertEqual(Payment.objects.exclude(receipt_number=None).count(), 1)
        self.assertEqual(AuditLog.objects.filter(action="payment.confirmed").count(), 1)

    def test_bad_signature_is_ignored(self):
        self.start()
        self.provider.settle(self.tx().reference, providers.SUCCESS, self.booking.total_xaf)
        self.assertEqual(self.notify(signature="forged").status_code, 400)
        self.assertEqual(Payment.objects.get().status, "PENDING")
        self.assertTrue(ProviderEvent.objects.filter(kind="NOTIFICATION", accepted=False).exists())

    def test_notification_claim_is_not_trusted_without_the_provider_status(self):
        self.start()                                     # provider side still PENDING
        self.notify()
        self.assertEqual(Payment.objects.get().status, "PENDING")

    def test_return_page_never_confirms_by_itself(self):
        self.start()
        response = self.client.get(reverse("payments:online_return", args=[self.tx().reference]))
        self.assertRedirects(response, reverse("booking:detail", args=[self.booking.pnr]))
        self.assertEqual(Payment.objects.get().status, "PENDING")

    def test_wrong_amount_goes_to_review(self):
        self.start()
        self.provider.settle(self.tx().reference, providers.SUCCESS, 100)
        self.notify()
        payment = Payment.objects.get()
        self.booking.refresh_from_db()
        self.assertEqual((payment.status, payment.needs_review, self.booking.status), ("PENDING", True, "PENDING"))
        self.assertIn("montant", payment.review_note)

    def test_money_received_after_the_booking_expired_goes_to_review(self):
        self.start()
        Booking.objects.filter(pk=self.booking.pk).update(status="EXPIRED")
        self.provider.settle(self.tx().reference, providers.SUCCESS, self.booking.total_xaf)
        self.notify()
        payment = Payment.objects.get()
        self.assertTrue(payment.needs_review)
        self.assertEqual(payment.receipt_number, None)


class FailureTests(OnlineTestCase):
    def test_failure_then_a_new_attempt(self):
        self.start()
        self.provider.settle(self.tx().reference, providers.FAILED, self.booking.total_xaf)
        self.notify()
        self.assertEqual(Payment.objects.get().status, "FAILED")
        self.start()
        self.assertEqual(Payment.objects.filter(status="PENDING").count(), 1)

    def test_running_attempt_blocks_then_is_given_up_after_15_minutes(self):
        self.start()                                     # customer closed the provider page
        with self.assertRaises(services.PaymentError):
            self.start()                                 # may still be paying in another tab
        ProviderTransaction.objects.update(created_at=timezone.now() - timedelta(minutes=20))
        self.start()                                     # later: the old attempt is given up
        self.assertEqual(sorted(Payment.objects.values_list("status", flat=True)), ["FAILED", "PENDING"])

    def test_late_success_after_abandon_is_never_lost(self):
        self.start()
        ProviderTransaction.objects.update(created_at=timezone.now() - timedelta(hours=3))
        online.reconcile_pending()                       # abandoned
        tx = self.tx()
        self.assertEqual(tx.status, "EXPIRED")
        self.provider.settle(tx.reference, providers.SUCCESS, self.booking.total_xaf)   # paid late after all
        online.reconcile_pending()
        payment = Payment.objects.get()
        self.assertEqual((self.tx().status, payment.needs_review), ("SUCCESS", True))
        self.assertIn("APRÈS abandon", payment.review_note)

    def test_daily_job_rechecks_and_abandons_old_attempts(self):
        self.start()
        ProviderTransaction.objects.update(created_at=timezone.now() - timedelta(hours=3))
        self.assertEqual(online.reconcile_pending(), 1)
        self.assertEqual((self.tx().status, Payment.objects.get().status), ("EXPIRED", "FAILED"))

    def test_daily_job_applies_a_success_the_provider_never_notified(self):
        self.start()
        self.provider.settle(self.tx().reference, providers.SUCCESS, self.booking.total_xaf)
        ProviderTransaction.objects.update(created_at=timezone.now() - timedelta(minutes=10))
        online.reconcile_pending()
        self.assertEqual(Payment.objects.get().status, "CONFIRMED")


class OtherSubjectsTests(OnlineTestCase):
    def test_invoice_partial_payment_online(self):
        from django.contrib.auth import get_user_model

        from accounts.models import Company
        from billing.services import generate_invoices
        company = Company.objects.create(name="Client SARL", billing_email="f@client.test", credit_limit_xaf=500000)
        buyer = get_user_model().objects.create_user("achats@client.test", password="pw-not-used-123")
        booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email="achats@client.test",
            phone="+237600000000", customer=buyer, company=company, on_credit=True)
        Booking.objects.filter(pk=booking.pk).update(created_at=timezone.now() - timedelta(days=70))
        invoice = generate_invoices()[0]
        self.start(invoice, amount_xaf=10000)
        self.provider.settle(self.tx().reference, providers.SUCCESS, 10000)
        self.notify()
        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.remaining_xaf), ("PARTIAL", invoice.total_xaf - 10000))

    def test_visa_fee_online_success_and_failure(self):
        from visas.models import VisaApplication
        from visas.tests import VisaTestCase
        VisaTestCase.setUp(self)
        app = VisaTestCase.complete(self, VisaTestCase.create(self))
        self.method.refresh_from_db()
        self.start(app)
        self.provider.settle(self.tx().reference, providers.FAILED, app.fee_xaf)
        self.notify()
        app.refresh_from_db()
        self.assertEqual(app.status, VisaApplication.Status.DRAFT)
        self.start(app)
        tx = ProviderTransaction.objects.get(status="STARTED")
        self.provider.settle(tx.reference, providers.SUCCESS, app.fee_xaf)
        online.refresh_transaction(tx)
        app.refresh_from_db()
        self.assertEqual(app.status, VisaApplication.Status.SUBMITTED)


class PayPageTests(OnlineTestCase):
    def verify(self):
        from booking.access import SESSION_KEY
        session = self.client.session
        session[SESSION_KEY] = [self.booking.pnr]
        session.save()

    def test_online_method_sends_to_provider_then_return_confirms_nothing_alone(self):
        self.verify()
        url = reverse("payments:pay", args=[self.booking.pnr])
        page = self.client.get(url)
        self.assertContains(page, 'data-online="1"')
        response = self.client.post(url, {"method": self.method.pk})
        tx = self.tx()
        self.assertRedirects(response, reverse("payments:test_provider_page", args=[tx.reference]))
        self.assertContains(self.client.get(url), "Continuer le paiement")       # running attempt
        self.client.post(reverse("payments:test_provider_page", args=[tx.reference]), {"outcome": "pay"})
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "CONFIRMED")
        self.assertEqual(Payment.objects.get().receipt_number[:3], "RC-")

    def test_test_provider_page_does_not_exist_without_the_test_provider(self):
        self.start()
        with override_settings(PAYMENT_PROVIDERS={"manual": {}}):
            self.assertEqual(self.client.get(reverse("payments:test_provider_page", args=[self.tx().reference])).status_code, 404)


class ConsoleReviewTests(OnlineTestCase):
    def test_review_case_is_listed_confirmed_by_accounting_then_closed(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        self.start()
        self.provider.settle(self.tx().reference, providers.SUCCESS, 100)          # wrong amount
        self.notify()
        payment = Payment.objects.get()
        agent = get_user_model().objects.create_user("agent@iba.test", password="pw-not-used-123")
        agent.groups.add(Group.objects.get(name="Agent"))
        accountant = get_user_model().objects.create_user("compta@iba.test", password="pw-not-used-123")
        accountant.groups.add(Group.objects.get(name="Comptabilité"))

        self.client.force_login(agent)
        self.assertContains(self.client.get(reverse("console:payments") + "?statut=examiner"), self.booking.pnr)
        detail = self.client.get(reverse("console:payment_detail", args=[payment.pk]))
        self.assertContains(detail, self.tx().reference)
        self.assertContains(detail, "montant reçu 100")
        self.assertEqual(self.client.post(reverse("console:payment_resolve", args=[payment.pk]),
                                          {"note": "x"}).status_code, 403)

        self.client.force_login(accountant)
        self.client.post(reverse("console:payment_confirm", args=[payment.pk]), {"note": "Vu chez le prestataire"})
        self.client.post(reverse("console:payment_resolve", args=[payment.pk]), {"note": ""})        # note required
        payment.refresh_from_db()
        self.assertEqual((payment.status, payment.needs_review), ("CONFIRMED", True))
        self.client.post(reverse("console:payment_resolve", args=[payment.pk]), {"note": "Différence remboursée"})
        payment.refresh_from_db()
        self.assertFalse(payment.needs_review)
        self.assertIn("Différence remboursée", payment.review_note)
