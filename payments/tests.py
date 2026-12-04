import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from booking import services as booking_services
from booking.models import Booking
from booking.tests import PAX, make_flights
from core.models import AuditLog

from . import services
from .models import PaymentMethod

PDF = b"%PDF-1.7\n%proof\n"


def proof():
    return SimpleUploadedFile("recu.pdf", PDF, content_type="application/pdf")


class PrivateFilesTestCase(TestCase):
    """Private files go to a temporary folder during tests."""

    def setUp(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        storages = {
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                        "OPTIONS": {"location": root, "base_url": None}},
        }
        override = override_settings(STORAGES=storages)
        override.enable()
        self.addCleanup(override.disable)
        super().setUp()


def active_method(kind="OM"):
    method = PaymentMethod.objects.get(kind=kind)
    method.is_active = True
    method.account_details = "Marchand IBA : 000000"
    method.save()
    return method


class ServiceTests(PrivateFilesTestCase):
    def setUp(self):
        super().setUp()
        self.out, _back = make_flights(seats=5)
        self.booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX * 2, email="a@b.cm", phone="+237600000000")
        self.om = active_method("OM")

    def declare(self, **kw):
        args = {"reference": "OM-123456", "proof": proof()}
        args.update(kw)
        return services.declare_payment(self.booking, self.om, **args)

    def test_declaration_uses_the_booking_total_and_needs_proof_and_reference(self):
        with self.assertRaises(services.PaymentError):
            self.declare(proof=None)
        with self.assertRaises(services.PaymentError):
            self.declare(reference="")
        payment = self.declare()
        self.assertEqual((payment.status, payment.amount_xaf), ("DECLARED", self.booking.total_xaf))
        self.assertTrue(payment.proof.name.startswith("payment-proofs/"))
        self.assertTrue(AuditLog.objects.filter(action="payment.declared").exists())

    def test_inactive_method_and_second_declaration_are_refused(self):
        cash = PaymentMethod.objects.get(kind="CASH")
        with self.assertRaises(services.PaymentError):
            services.declare_payment(self.booking, cash)
        self.declare()
        with self.assertRaises(services.PaymentError):
            self.declare()

    def test_declared_payment_pauses_the_hold_and_blocks_cancel(self):
        self.declare()
        Booking.objects.filter(pk=self.booking.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        booking_services.expire_holds()
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "PENDING")
        with self.assertRaises(booking_services.BookingError):
            booking_services.cancel_booking(self.booking)

    def test_confirm_numbers_receipts_without_gaps_and_is_idempotent(self):
        first = services.confirm_payment(self.declare())
        year = timezone.localtime().year
        self.assertEqual(first.receipt_number, f"RC-{year}-000001")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "CONFIRMED")
        again = services.confirm_payment(first)
        self.assertEqual(again.receipt_number, first.receipt_number)
        self.assertEqual(AuditLog.objects.filter(action="payment.confirmed").count(), 1)

        other = booking_services.create_booking(outbound_id=self.out.pk, inbound_id=None, passengers=PAX,
                                                email="c@d.cm", phone="+237600000001")
        second = services.confirm_payment(services.declare_payment(other, self.om, reference="X1", proof=proof()))
        self.assertEqual(second.receipt_number, f"RC-{year}-000002")

    def test_reject_needs_a_reason_gives_extra_time_and_allows_a_new_declaration(self):
        payment = self.declare()
        with self.assertRaises(services.PaymentError):
            services.reject_payment(payment, reason=" ")
        Booking.objects.filter(pk=self.booking.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        services.reject_payment(payment, reason="Aucun versement reçu sur le compte OM.")
        self.booking.refresh_from_db()
        self.assertGreater(self.booking.expires_at, timezone.now() + timedelta(hours=1))
        with self.assertRaises(services.PaymentError):
            services.confirm_payment(payment)               # a refusal is final
        self.assertEqual(self.declare().status, "DECLARED")  # the customer may try again

    def test_confirm_refused_when_booking_is_no_longer_pending(self):
        payment = self.declare()
        Booking.objects.filter(pk=self.booking.pk).update(status="CANCELLED")
        with self.assertRaises(services.PaymentError):
            services.confirm_payment(payment)
        payment.refresh_from_db()
        self.assertEqual((payment.status, payment.receipt_number), ("DECLARED", None))

    def test_expired_or_paid_booking_cannot_be_paid(self):
        Booking.objects.filter(pk=self.booking.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        with self.assertRaises(services.PaymentError):
            self.declare()
        Booking.objects.filter(pk=self.booking.pk).update(expires_at=timezone.now() + timedelta(hours=3),
                                                          status="CONFIRMED")
        with self.assertRaises(services.PaymentError):
            self.declare()

    def test_payments_cannot_be_edited_from_the_admin(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse
        payment = self.declare()
        self.client.force_login(get_user_model().objects.create_superuser("boss@iba.test", "pw-not-used-12"))
        url = reverse("admin:payments_payment_change", args=[payment.pk])
        self.client.post(url, {"status": "CONFIRMED"})
        payment.refresh_from_db()
        self.assertEqual(payment.status, "DECLARED")
        self.assertEqual(self.client.get(reverse("admin:payments_payment_add")).status_code, 403)
