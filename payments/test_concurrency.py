"""Real concurrency (two confirmations at the same instant). Needs PostgreSQL: SQLite ignores row locks,
so these tests are skipped there. The CI and the local PostgreSQL run execute them."""
import threading
import unittest

from django.db import connection, connections
from django.test import TransactionTestCase

from booking import services as booking_services
from booking.tests import PAX, make_flights

from . import services
from .models import Payment, PaymentMethod, ReceiptCounter


@unittest.skipUnless(connection.vendor == "postgresql", "needs PostgreSQL row locks")
class ConcurrentConfirmationTests(TransactionTestCase):
    def _payment(self, method, index):
        booking = booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email=f"c{index}@b.cm", phone="+237600000000")
        return Payment.objects.create(booking=booking, method=method, amount_xaf=booking.total_xaf)

    def setUp(self):
        self.out, _back = make_flights(seats=9)
        self.cash = PaymentMethod.objects.get_or_create(kind="CASH", defaults={"label_fr": "Espèces",
                                                                                "label_en": "Cash"})[0]

    def run_together(self, functions):
        barrier, errors = threading.Barrier(len(functions)), []

        def wrap(fn):
            try:
                barrier.wait()
                fn()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=wrap, args=(fn,)) for fn in functions]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return errors

    def test_same_payment_confirmed_twice_at_once_gives_one_receipt(self):
        payment = self._payment(self.cash, 1)
        errors = self.run_together([lambda: services.confirm_payment(payment)] * 2)
        self.assertEqual(errors, [])
        payment.refresh_from_db()
        self.assertEqual(payment.status, "CONFIRMED")
        self.assertEqual(ReceiptCounter.objects.get().last, 1)          # no number used twice or skipped

    def test_different_payments_at_once_get_consecutive_numbers(self):
        payments = [self._payment(self.cash, i) for i in range(5)]
        errors = self.run_together([lambda p=p: services.confirm_payment(p) for p in payments])
        self.assertEqual(errors, [])
        numbers = sorted(int(p.receipt_number.rsplit("-", 1)[1]) for p in Payment.objects.all())
        self.assertEqual(numbers, [1, 2, 3, 4, 5])
