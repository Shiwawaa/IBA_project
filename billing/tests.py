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
