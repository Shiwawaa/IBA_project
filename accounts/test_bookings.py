from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from booking import services
from booking.models import Booking
from booking.tests import PAX, make_flights

from .models import Company, CompanyMember, CustomerProfile


def checkout_data(out):
    return {"out": out.pk, "adults": 1, "currency": "XAF", "first_name_0": "Jean", "last_name_0": "Mbarga",
            "email": "jean@example.cm", "phone": "+237 655 00 11 22"}


class BookingOwnershipTests(TestCase):
    def setUp(self):
        self.out, _back = make_flights(seats=5)
        User = get_user_model()
        self.jean = User.objects.create_user("jean@example.cm", password="pw-not-used-123")
        CustomerProfile.objects.create(user=self.jean, phone="+237 655 00 11 22")

    def test_logged_in_booking_belongs_to_the_account_and_is_prefilled(self):
        self.client.force_login(self.jean)
        page = self.client.get(reverse("booking:checkout"), {"out": self.out.pk, "adults": 1})
        self.assertContains(page, 'value="jean@example.cm"')
        self.assertContains(page, 'value="+237 655 00 11 22"')
        self.client.post(reverse("booking:checkout"), checkout_data(self.out))
        booking = Booking.objects.get()
        self.assertEqual((booking.customer, booking.company, booking.payment_mode), (self.jean, None, "PREPAID"))

    def test_company_member_booking_is_linked_to_the_company(self):
        company = Company.objects.create(name="Client SARL", billing_email="f@client.test")
        CompanyMember.objects.create(user=self.jean, company=company)
        self.client.force_login(self.jean)
        self.client.post(reverse("booking:checkout"), checkout_data(self.out))
        self.assertEqual(Booking.objects.get().company, company)

    def test_booking_without_account_still_works(self):
        response = self.client.post(reverse("booking:checkout"), checkout_data(self.out))
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(Booking.objects.get().customer)


class ClaimBookingTests(TestCase):
    def setUp(self):
        self.out, _back = make_flights(seats=5)
        self.booking = services.create_booking(outbound_id=self.out.pk, inbound_id=None, passengers=PAX,
                                               email="a@b.cm", phone="+237600000000")
        User = get_user_model()
        self.jean = User.objects.create_user("jean@example.cm", password="pw-not-used-123")
        self.other = User.objects.create_user("other@example.cm", password="pw-not-used-123")

    def claim(self, user, surname):
        self.client.force_login(user)
        return self.client.post(reverse("accounts:claim_booking"),
                                {"pnr": self.booking.pnr.lower(), "last_name": surname})

    def test_right_surname_attaches_the_booking(self):
        from core.models import AuditLog
        self.assertRedirects(self.claim(self.jean, "MBARGA"), reverse("accounts:dashboard"))
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.customer, self.jean)
        self.assertTrue(AuditLog.objects.filter(action="booking.claimed", object_repr=self.booking.pnr).exists())

    def test_wrong_surname_is_refused(self):
        self.assertContains(self.claim(self.jean, "Dupont"), "Aucune réservation")
        self.booking.refresh_from_db()
        self.assertIsNone(self.booking.customer)

    def test_booking_of_another_account_cannot_be_taken(self):
        self.claim(self.other, "Mbarga")
        self.assertContains(self.claim(self.jean, "Mbarga"), "Aucune réservation")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.customer, self.other)

    def test_find_booking_ignores_case_and_accents(self):
        self.assertEqual(services.find_booking(self.booking.pnr.lower(), "mbârga"), self.booking)
        self.assertIsNone(services.find_booking("", "Mbarga"))
        self.assertIsNone(services.find_booking(self.booking.pnr, ""))
