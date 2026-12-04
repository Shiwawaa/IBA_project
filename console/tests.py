from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from booking import services as booking_services
from booking.models import Booking
from booking.tests import PAX, make_flights
from core.permissions import ACCOUNTING, AGENT
from payments import services as payment_services
from payments.models import Payment, PaymentMethod
from payments.tests import PDF, PrivateFilesTestCase, active_method


def staff(email, group):
    user = get_user_model().objects.create_user(email, password="pw-not-used-123")
    user.groups.add(Group.objects.get(name=group))
    return user


class ConsolePaymentTests(PrivateFilesTestCase):
    def setUp(self):
        super().setUp()
        self.out, _back = make_flights(seats=5)
        self.booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email="a@b.cm", phone="+237600000000")
        self.payment = payment_services.declare_payment(
            self.booking, active_method("OM"), reference="OM-1",
            proof=SimpleUploadedFile("r.pdf", PDF, content_type="application/pdf"))
        self.agent = staff("agent@iba.test", AGENT)
        self.accountant = staff("compta@iba.test", ACCOUNTING)
        self.customer = get_user_model().objects.create_user("client@iba.test", password="pw-not-used-123")

    def urls(self):
        pk = self.payment.pk
        return {
            "detail": reverse("console:payment_detail", args=[pk]),
            "proof": reverse("console:payment_proof", args=[pk]),
            "confirm": reverse("console:payment_confirm", args=[pk]),
            "reject": reverse("console:payment_reject", args=[pk]),
            "booking": reverse("console:booking_detail", args=[self.booking.pnr]),
        }

    def test_customer_and_visitor_get_nothing(self):
        for name, url in self.urls().items():
            send = self.client.post if name in ("confirm", "reject") else self.client.get
            self.client.logout()
            self.assertEqual(send(url).status_code, 302, url)                  # to the console login
            self.client.force_login(self.customer)
            self.assertEqual(send(url).status_code, 403, url)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "DECLARED")

    def test_agent_sees_the_queue_and_proof_but_cannot_decide(self):
        self.client.force_login(self.agent)
        self.assertContains(self.client.get(reverse("console:payments")), self.booking.pnr)
        response = self.client.get(self.urls()["proof"])
        self.assertEqual(b"".join(response.streaming_content), PDF)
        response.close()
        self.assertEqual(self.client.post(self.urls()["confirm"]).status_code, 403)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "DECLARED")

    def test_accountant_confirms(self):
        self.client.force_login(self.accountant)
        self.client.post(self.urls()["confirm"], {"note": "Vu sur le relevé OM"})
        self.payment.refresh_from_db()
        self.booking.refresh_from_db()
        self.assertEqual((self.payment.status, self.booking.status), ("CONFIRMED", "CONFIRMED"))
        self.assertEqual(self.payment.decided_by, self.accountant)

    def test_accountant_rejects_with_reason(self):
        self.client.force_login(self.accountant)
        self.client.post(self.urls()["reject"], {"reason": ""})
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "DECLARED")                    # no reason, no refusal
        self.client.post(self.urls()["reject"], {"reason": "Rien reçu"})
        self.payment.refresh_from_db()
        self.assertEqual((self.payment.status, self.payment.decision_note), ("REJECTED", "Rien reçu"))

    def test_counter_payment_confirms_at_once(self):
        payment_services.reject_payment(self.payment, reason="test")
        cash = PaymentMethod.objects.get(kind="CASH")                         # inactive online, fine at the counter
        self.client.force_login(self.agent)
        self.client.post(self.urls()["booking"], {"method": cash.pk})
        self.assertEqual(Booking.objects.get(pk=self.booking.pk).status, "PENDING")   # agents cannot take money
        self.client.force_login(self.accountant)
        self.client.post(self.urls()["booking"], {"method": cash.pk, "reference": "", "note": ""})
        self.assertEqual(Booking.objects.get(pk=self.booking.pk).status, "CONFIRMED")
        self.assertTrue(Payment.objects.filter(method=cash, status="CONFIRMED").exists())

    def test_cash_is_not_offered_online(self):
        cash = PaymentMethod.objects.get(kind="CASH")
        cash.is_active = True
        cash.save()
        from payments.forms import DeclarePaymentForm
        self.assertNotIn(cash, DeclarePaymentForm().fields["method"].queryset)
