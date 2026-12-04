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


class MySpaceVisibilityTests(TestCase):
    """Customer A never sees customer B; a booker sees only their own; a manager sees the company's."""

    def setUp(self):
        self.out, _back = make_flights(seats=9)
        User = get_user_model()
        self.alice = User.objects.create_user("alice@example.cm", password="pw-not-used-123")
        self.bob = User.objects.create_user("bob@example.cm", password="pw-not-used-123")
        self.manager = User.objects.create_user("manager@client.test", password="pw-not-used-123")
        self.company = Company.objects.create(name="Client SARL", billing_email="f@client.test")
        CompanyMember.objects.create(user=self.alice, company=self.company, role="BOOKER")
        CompanyMember.objects.create(user=self.bob, company=self.company, role="BOOKER")
        CompanyMember.objects.create(user=self.manager, company=self.company, role="MANAGER")
        self.a = self.book(self.alice)
        self.b = self.book(self.bob)

    def book(self, user):
        return services.create_booking(outbound_id=self.out.pk, inbound_id=None, passengers=PAX, email=user.email,
                                       phone="+237600000000", customer=user, company=self.company)

    def pnrs_on(self, user, url_name):
        self.client.force_login(user)
        context = self.client.get(reverse(url_name)).context
        rows = context["page"].object_list if "page" in context else context["recent"]
        return {b.pnr for b in rows}

    def test_booker_sees_only_own_bookings(self):
        self.assertEqual(self.pnrs_on(self.alice, "accounts:bookings"), {self.a.pnr})
        self.assertEqual(self.pnrs_on(self.alice, "accounts:dashboard"), {self.a.pnr})

    def test_manager_sees_company_bookings(self):
        self.assertEqual(self.pnrs_on(self.manager, "accounts:bookings"), {self.a.pnr, self.b.pnr})

    def test_customer_cannot_open_or_cancel_someone_elses_booking(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse("booking:detail", args=[self.a.pnr])).status_code, 200)
        self.assertEqual(self.client.get(reverse("booking:detail", args=[self.b.pnr])).status_code, 302)
        self.client.post(reverse("booking:cancel", args=[self.b.pnr]))
        self.b.refresh_from_db()
        self.assertEqual(self.b.status, "PENDING")

    def test_profile_update_and_language(self):
        self.client.force_login(self.alice)
        response = self.client.post(reverse("accounts:profile"), {
            "first_name": "Alice", "last_name": "Ngo", "phone": "+237 699 00 00 00", "preferred_language": "en"})
        self.assertRedirects(response, reverse("accounts:profile"))
        self.alice.refresh_from_db()
        self.assertEqual((self.alice.first_name, self.alice.profile.preferred_language), ("Alice", "en"))
        self.assertEqual(response.cookies["django_language"].value, "en")

    def test_password_change_requires_old_password(self):
        self.client.force_login(self.alice)
        bad = self.client.post(reverse("accounts:password_change"), {
            "old_password": "wrong", "new_password1": "brand-new-password-1", "new_password2": "brand-new-password-1"})
        self.assertEqual(bad.status_code, 200)
        ok = self.client.post(reverse("accounts:password_change"), {
            "old_password": "pw-not-used-123", "new_password1": "brand-new-password-1",
            "new_password2": "brand-new-password-1"})
        self.assertRedirects(ok, reverse("accounts:profile"))

    def test_customer_pages_redirect_visitors_to_customer_login(self):
        from core.tests import _all_url_patterns
        routes = [r for r, cb, _ns in _all_url_patterns()
                  if getattr(cb, "iba_access", None) == "customer" and "<" not in r]
        self.assertGreaterEqual(len(routes), 4)
        for route in routes:
            response = self.client.get("/" + route)
            self.assertEqual(response.status_code, 302, route)
            self.assertTrue(response["Location"].startswith(reverse("accounts:login")), route)
