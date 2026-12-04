from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Company, CompanyMember
from booking import services as booking_services
from booking.models import Booking
from booking.tests import PAX, make_flights

from . import credit


class CreditTestCase(TestCase):
    """A company with a 200 000 XAF credit limit; one-way DLA→NSI tickets cost 45 000 XAF."""

    def setUp(self):
        self.out, self.back = make_flights(seats=9)
        self.company = Company.objects.create(name="Client SARL", billing_email="factures@client.test",
                                              credit_limit_xaf=200000)
        self.member = get_user_model().objects.create_user("achats@client.test", password="pw-not-used-123")
        CompanyMember.objects.create(user=self.member, company=self.company, role="MANAGER")

    def book(self, n=1, on_credit=True, company=None):
        return booking_services.create_booking(
            outbound_id=self.out.pk, inbound_id=None, passengers=PAX * n, email="achats@client.test",
            phone="+237600000000", customer=self.member, company=company or self.company, on_credit=on_credit)


class CreditTests(CreditTestCase):
    def test_credit_booking_is_confirmed_at_once_and_counts_in_the_balance(self):
        booking = self.book(2)
        self.assertEqual((booking.status, booking.payment_mode), ("CONFIRMED", "CREDIT"))
        self.assertEqual(credit.open_balance(self.company), 90000)
        self.assertEqual(credit.available_credit(self.company), 110000)

    def test_over_the_limit_is_refused_and_takes_no_seat(self):
        self.book(4)                                   # 180 000
        with self.assertRaises(booking_services.BookingError):
            self.book(1)                               # +45 000 > 200 000
        self.out.refresh_from_db()
        self.assertEqual(self.out.seats_available, 5)

    def test_prepaid_bookings_do_not_use_credit(self):
        self.book(2, on_credit=False)
        self.assertEqual(credit.open_balance(self.company), 0)

    def test_company_without_limit_or_inactive_cannot_book_on_credit(self):
        self.company.credit_limit_xaf = 0
        self.company.save()
        with self.assertRaises(booking_services.BookingError):
            self.book()
        self.company.credit_limit_xaf, self.company.is_active = 200000, False
        self.company.save()
        with self.assertRaises(booking_services.BookingError):
            self.book()

    def test_checkout_offers_and_applies_company_billing(self):
        self.client.force_login(self.member)
        page = self.client.get(reverse("booking:checkout"), {"out": self.out.pk, "adults": 1})
        self.assertContains(page, "Facturer à Client SARL")
        self.client.post(reverse("booking:checkout"), {
            "out": self.out.pk, "adults": 1, "currency": "XAF", "first_name_0": "Jean", "last_name_0": "Mbarga",
            "email": "achats@client.test", "phone": "+237 655 00 11 22", "payment_mode": "CREDIT"})
        booking = Booking.objects.get()
        self.assertEqual((booking.status, booking.payment_mode, booking.company), ("CONFIRMED", "CREDIT",
                                                                                   self.company))

    def test_individual_cannot_force_credit(self):
        alone = get_user_model().objects.create_user("solo@example.cm", password="pw-not-used-123")
        self.client.force_login(alone)
        self.client.post(reverse("booking:checkout"), {
            "out": self.out.pk, "adults": 1, "currency": "XAF", "first_name_0": "Jean", "last_name_0": "Mbarga",
            "email": "solo@example.cm", "phone": "+237 655 00 11 22", "payment_mode": "CREDIT"})
        self.assertEqual((Booking.objects.get().status, Booking.objects.get().payment_mode), ("PENDING", "PREPAID"))


class InvoiceGenerationTests(CreditTestCase):
    def setUp(self):
        super().setUp()
        from datetime import date, datetime, time
        from zoneinfo import ZoneInfo
        self.tz = ZoneInfo("Africa/Douala")
        self.date, self.datetime, self.time = date, datetime, time

    def book_on(self, day, n=1):
        booking = self.book(n)
        Booking.objects.filter(pk=booking.pk).update(
            created_at=self.datetime.combine(day, self.time(12), tzinfo=self.tz))
        return booking

    def test_periods(self):
        from .services import period_for
        d = self.date
        self.assertEqual(period_for(d(2026, 2, 15), "FORTNIGHT"), (d(2026, 2, 1), d(2026, 2, 15)))
        self.assertEqual(period_for(d(2026, 2, 16), "FORTNIGHT"), (d(2026, 2, 16), d(2026, 2, 28)))
        self.assertEqual(period_for(d(2028, 2, 20), "MONTH"), (d(2028, 2, 1), d(2028, 2, 29)))

    def test_monthly_invoice_groups_the_period_once_and_numbers_without_gaps(self):
        from .models import Invoice
        from .services import generate_invoices
        d = self.date
        a = self.book_on(d(2026, 3, 2))
        b = self.book_on(d(2026, 3, 30), n=2)
        april = self.book_on(d(2026, 4, 1))
        self.assertEqual(generate_invoices(today=d(2026, 3, 31)), [])          # March not over yet
        created = generate_invoices(today=d(2026, 4, 1))
        self.assertEqual(len(created), 1)
        invoice = created[0]
        self.assertEqual(invoice.number, "FA-2026-00001")
        self.assertEqual(invoice.total_xaf, a.total_xaf + b.total_xaf)
        self.assertEqual(invoice.due_on, d(2026, 4, 16))                        # 15 days terms
        self.assertEqual({line.booking_id for line in invoice.lines.all()}, {a.pk, b.pk})
        self.assertEqual(generate_invoices(today=d(2026, 4, 2)), [])            # safe to run twice
        self.assertEqual(generate_invoices(today=d(2026, 5, 1))[0].number, "FA-2026-00002")
        self.assertEqual(Invoice.objects.get(number="FA-2026-00002").lines.get().booking, april)

    def test_balance_moves_from_bookings_to_invoice(self):
        from .services import generate_invoices
        self.book_on(self.date(2026, 3, 2), n=2)
        before = credit.open_balance(self.company)
        generate_invoices(today=self.date(2026, 4, 1))
        self.assertEqual(credit.open_balance(self.company), before)

    def test_invoice_e_mailed_once_to_billing_and_managers_then_reminders(self):
        from django.core import mail

        from .services import generate_invoices, send_new_invoices, send_reminders
        d = self.date
        self.book_on(d(2026, 3, 2))
        invoice = generate_invoices(today=d(2026, 4, 1))[0]
        self.assertEqual(send_new_invoices(), 1)
        self.assertEqual(send_new_invoices(), 0)
        self.assertEqual(sorted(mail.outbox[0].to), ["achats@client.test", "factures@client.test"])
        self.assertIn(invoice.number, mail.outbox[0].subject)
        self.assertEqual(send_reminders(today=d(2026, 4, 13)), 1)               # 3 days before 16/04
        self.assertEqual(send_reminders(today=d(2026, 4, 13)), 0)               # once a day
        self.assertEqual(send_reminders(today=d(2026, 4, 17)), 1)               # overdue
        self.assertEqual(send_reminders(today=d(2026, 4, 20)), 0)               # weekly only
        self.assertEqual(send_reminders(today=d(2026, 4, 24)), 1)
        self.assertIn("retard", mail.outbox[-1].subject)

    def test_cannot_cancel_an_invoiced_booking(self):
        from .services import generate_invoices
        booking = self.book_on(self.date(2026, 3, 2))
        generate_invoices(today=self.date(2026, 4, 1))
        with self.assertRaises(booking_services.BookingError):
            booking_services.cancel_booking(booking)


class InvoicePageTests(CreditTestCase):
    def setUp(self):
        super().setUp()
        from datetime import date, datetime, time
        from zoneinfo import ZoneInfo

        from .services import generate_invoices
        booking = self.book()
        Booking.objects.filter(pk=booking.pk).update(
            created_at=datetime.combine(date(2026, 3, 2), time(12), tzinfo=ZoneInfo("Africa/Douala")))
        self.invoice = generate_invoices(today=date(2026, 4, 1))[0]
        self.booker = get_user_model().objects.create_user("booker@client.test", password="pw-not-used-123")
        CompanyMember.objects.create(user=self.booker, company=self.company, role="BOOKER")
        self.url = reverse("billing:invoice", args=[self.invoice.number])

    def test_manager_sees_invoices_booker_and_other_company_do_not(self):
        self.client.force_login(self.member)
        self.assertContains(self.client.get(reverse("billing:invoices")), self.invoice.number)
        self.assertContains(self.client.get(self.url), "Client SARL")
        self.client.force_login(self.booker)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        other = Company.objects.create(name="Autre SA", billing_email="x@autre.test", credit_limit_xaf=1)
        boss = get_user_model().objects.create_user("boss@autre.test", password="pw-not-used-123")
        CompanyMember.objects.create(user=boss, company=other, role="MANAGER")
        self.client.force_login(boss)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_cron_needs_the_secret(self):
        from django.test import override_settings
        url = reverse("cron_billing")
        self.assertEqual(self.client.get(url).status_code, 404)                  # no secret configured
        with override_settings(CRON_SECRET="s3cret-value"):
            self.assertEqual(self.client.get(url, HTTP_AUTHORIZATION="Bearer wrong").status_code, 404)
            ok = self.client.get(url, HTTP_AUTHORIZATION="Bearer s3cret-value")
            self.assertEqual(ok.status_code, 200)
            self.assertIn("invoices", ok.json())


class InvoicePaymentTests(InvoicePageTests):
    """Reuses the invoice of InvoicePageTests (one 45 000 XAF booking, manager = self.member)."""

    def setUp(self):
        super().setUp()
        import shutil
        import tempfile

        from django.test import override_settings

        from payments.models import PaymentMethod
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        override = override_settings(STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                        "OPTIONS": {"location": root, "base_url": None}}})
        override.enable()
        self.addCleanup(override.disable)
        self.transfer = PaymentMethod.objects.get(kind="TRANSFER")
        self.transfer.is_active = True
        self.transfer.save()

    def declare(self, amount, user=None):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_login(user or self.member)
        return self.client.post(reverse("payments:pay_invoice", args=[self.invoice.number]), {
            "method": self.transfer.pk, "amount_xaf": amount, "reference": "VIR-001",
            "proof": SimpleUploadedFile("avis.pdf", b"%PDF-1.4\n%x\n", content_type="application/pdf")})

    def test_partial_then_full_payment(self):
        from payments import services
        from payments.models import Payment
        self.declare(20000)
        services.confirm_payment(Payment.objects.get(status="DECLARED"))
        self.invoice.refresh_from_db()
        self.assertEqual((self.invoice.status, self.invoice.remaining_xaf), ("PARTIAL", 25000))
        self.assertEqual(credit.open_balance(self.company), 25000)
        self.declare(25000)
        confirmed = services.confirm_payment(Payment.objects.get(status="DECLARED"))
        self.invoice.refresh_from_db()
        self.assertEqual((self.invoice.status, self.invoice.remaining_xaf), ("PAID", 0))
        self.assertTrue(confirmed.receipt_number.startswith("RC-"))
        self.assertEqual(credit.open_balance(self.company), 0)

    def test_cannot_pay_more_than_remaining_or_declare_twice(self):
        from payments.models import Payment
        self.assertContains(self.declare(50000), "dépasse")
        self.assertEqual(Payment.objects.count(), 0)
        self.declare(10000)
        self.declare(10000)
        self.assertEqual(Payment.objects.count(), 1)

    def test_booker_cannot_pay_invoices(self):
        from payments.models import Payment
        self.assertEqual(self.declare(10000, user=self.booker).status_code, 403)
        self.assertEqual(Payment.objects.count(), 0)

    def test_staff_records_a_cheque_in_the_console(self):
        from django.contrib.auth.models import Group

        from payments.models import Payment, PaymentMethod
        accountant = get_user_model().objects.create_user("compta@iba.test", password="pw-not-used-123")
        accountant.groups.add(Group.objects.get(name="Comptabilité"))
        self.client.force_login(accountant)
        cheque = PaymentMethod.objects.get(kind="CHEQUE")
        url = reverse("console:invoice_detail", args=[self.invoice.number])
        self.client.post(url, {"method": cheque.pk, "amount_xaf": 45000, "reference": "CHQ 123", "note": ""})
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, "PAID")
        self.assertEqual(Payment.objects.get().method, cheque)
        self.assertContains(self.client.get(reverse("console:payments") + "?statut=tous"), self.invoice.number)
