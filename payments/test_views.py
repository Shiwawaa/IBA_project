from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from booking import services as booking_services
from booking.access import SESSION_KEY
from booking.tests import PAX, make_flights

from .models import Payment
from .tests import PDF, PrivateFilesTestCase, active_method


class PayPageTests(PrivateFilesTestCase):
    def setUp(self):
        super().setUp()
        self.out, _back = make_flights(seats=5)
        self.booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email="a@b.cm", phone="+237600000000")
        self.om = active_method("OM")
        self.url = reverse("payments:pay", args=[self.booking.pnr])

    def verify_browser(self):
        session = self.client.session
        session[SESSION_KEY] = [self.booking.pnr]
        session.save()

    def post(self, **extra):
        data = {"method": self.om.pk, "reference": "OM-998877",
                "proof": SimpleUploadedFile("recu.pdf", PDF, content_type="application/pdf")}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_stranger_is_sent_away(self):
        self.assertRedirects(self.client.get(self.url), reverse("website:home") + "#reservation",
                             fetch_redirect_response=False)
        self.post()
        self.assertEqual(Payment.objects.count(), 0)

    def test_page_shows_active_methods_with_iba_details(self):
        self.verify_browser()
        page = self.client.get(self.url)
        self.assertContains(page, "Orange Money")
        self.assertContains(page, "Marchand IBA : 000000")
        self.assertNotContains(page, "Espèces à l")            # inactive method hidden

    def test_declare_then_detail_shows_review_and_hides_cancel(self):
        self.verify_browser()
        detail = reverse("booking:detail", args=[self.booking.pnr])
        self.assertRedirects(self.post(), detail)
        payment = Payment.objects.get()
        self.assertEqual((payment.status, payment.payer_reference), ("DECLARED", "OM-998877"))
        page = self.client.get(detail)
        self.assertContains(page, "IBA le vérifie")
        self.assertNotContains(page, reverse("booking:cancel", args=[self.booking.pnr]))
        self.assertRedirects(self.client.get(self.url), detail)   # cannot declare twice

    def test_disguised_file_is_refused(self):
        self.verify_browser()
        response = self.post(proof=SimpleUploadedFile("recu.pdf", b"MZ not a pdf", content_type="application/pdf"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ne correspond pas")
        self.assertEqual(Payment.objects.count(), 0)

    def test_rejected_payment_reason_is_shown(self):
        from . import services
        self.verify_browser()
        self.post()
        services.reject_payment(Payment.objects.get(), reason="Aucun versement trouvé.")
        page = self.client.get(reverse("booking:detail", args=[self.booking.pnr]))
        self.assertContains(page, "Aucun versement trouvé.")
        self.assertContains(page, self.url)

    def test_no_active_method_explains_how_to_pay(self):
        self.om.is_active = False
        self.om.save()
        self.verify_browser()
        self.assertContains(self.client.get(self.url), "pas encore disponible")


class ReceiptAndEmailTests(PrivateFilesTestCase):
    def setUp(self):
        super().setUp()
        from django.contrib.auth import get_user_model

        from accounts.models import CustomerProfile
        self.out, _back = make_flights(seats=5)
        self.jean = get_user_model().objects.create_user("jean@example.cm", password="pw-not-used-123")
        CustomerProfile.objects.create(user=self.jean, preferred_language="en")
        self.booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email="jean@example.cm",
            phone="+237600000000", customer=self.jean)
        self.payment = services_declare(self.booking)

    def test_confirmation_email_in_customer_language_and_receipt_page(self):
        from django.core import mail

        from . import services
        with self.captureOnCommitCallbacks(execute=True):
            payment = services.confirm_payment(self.payment)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Payment confirmed", mail.outbox[0].subject)
        self.assertIn(payment.receipt_number, mail.outbox[0].body)

        receipt = reverse("payments:receipt", args=[self.booking.pnr])
        self.assertRedirects(self.client.get(receipt), reverse("website:home") + "#reservation",
                             fetch_redirect_response=False)                     # stranger
        self.client.force_login(self.jean)
        page = self.client.get(receipt)
        self.assertContains(page, payment.receipt_number)
        self.assertContains(self.client.get(reverse("booking:detail", args=[self.booking.pnr])), receipt)

    def test_rejection_email_gives_reason_and_pay_link(self):
        from django.core import mail

        from . import services
        with self.captureOnCommitCallbacks(execute=True):
            services.reject_payment(self.payment, reason="No transfer found")
        self.assertIn("No transfer found", mail.outbox[0].body)
        self.assertIn(reverse("payments:pay", args=[self.booking.pnr]), mail.outbox[0].body)

    def test_no_receipt_before_confirmation(self):
        self.client.force_login(self.jean)
        receipt = reverse("payments:receipt", args=[self.booking.pnr])
        self.assertRedirects(self.client.get(receipt), reverse("booking:detail", args=[self.booking.pnr]))

    def test_mail_failure_does_not_undo_the_decision(self):
        from unittest import mock

        from . import services
        with mock.patch("payments.emails.send_mail", side_effect=OSError("SMTP down")), \
                self.captureOnCommitCallbacks(execute=True):
            services.confirm_payment(self.payment)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "CONFIRMED")


def services_declare(booking):
    from . import services
    return services.declare_payment(booking, active_method("OM"), reference="OM-1",
                                    proof=SimpleUploadedFile("r.pdf", PDF, content_type="application/pdf"))
