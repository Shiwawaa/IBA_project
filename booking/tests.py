from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import Airport, Booking, Flight


def make_flights(seats=3):
    dla = Airport.objects.create(code="DLA", city="Douala", name="Douala Intl", country="Cameroun")
    nsi = Airport.objects.create(code="NSI", city="Yaoundé", name="Nsimalen", country="Cameroun")
    day = timezone.localtime() + timedelta(days=5)
    dep = day.replace(hour=9, minute=0, second=0, microsecond=0)
    out = Flight.objects.create(number="QC101", origin=dla, destination=nsi, departure=dep,
                                arrival=dep + timedelta(hours=1), price_xaf=45000, seats_total=seats)
    back_dep = dep + timedelta(days=2)
    back = Flight.objects.create(number="QC102", origin=nsi, destination=dla, departure=back_dep,
                                 arrival=back_dep + timedelta(hours=1), price_xaf=40000, seats_total=seats)
    return out, back


PAX = [{"first_name": "Jean", "last_name": "Mbarga"}]


class ServiceTests(TestCase):
    def setUp(self):
        self.out, self.back = make_flights(seats=3)

    def book(self, n=1, inbound=True):
        return services.create_booking(
            outbound_id=self.out.pk, inbound_id=self.back.pk if inbound else None,
            passengers=PAX * n, email="a@b.cm", phone="+237600000000")

    def test_booking_decrements_seats_and_prices(self):
        b = self.book(2)
        self.out.refresh_from_db(); self.back.refresh_from_db()
        self.assertEqual((self.out.seats_available, self.back.seats_available), (1, 1))
        self.assertEqual(b.total_xaf, 2 * (45000 + 40000))
        self.assertEqual(len(b.pnr), 6)

    def test_cannot_overbook(self):
        self.book(3)
        with self.assertRaises(services.BookingError):
            self.book(1)
        self.out.refresh_from_db()
        self.assertEqual(self.out.seats_available, 0)

    def test_failed_return_leg_rolls_back_outbound_seats(self):
        Flight.objects.filter(pk=self.back.pk).update(seats_available=0)
        with self.assertRaises(services.BookingError):
            self.book(1)
        self.out.refresh_from_db()
        self.assertEqual(self.out.seats_available, 3)
        self.assertEqual(Booking.objects.count(), 0)

    def test_expired_hold_releases_seats(self):
        b = self.book(2, inbound=False)
        Booking.objects.filter(pk=b.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        services.expire_holds()
        b.refresh_from_db(); self.out.refresh_from_db()
        self.assertEqual(b.status, Booking.Status.EXPIRED)
        self.assertEqual(self.out.seats_available, 3)

    def test_paid_booking_does_not_expire(self):
        b = self.book(1, inbound=False)
        services.mark_paid(b)
        Booking.objects.filter(pk=b.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        services.expire_holds()
        b.refresh_from_db()
        self.assertEqual(b.status, Booking.Status.CONFIRMED)

    def test_cancel_releases_seats(self):
        b = self.book(2, inbound=False)
        services.cancel_booking(b)
        self.out.refresh_from_db()
        self.assertEqual(self.out.seats_available, 3)

    def test_search_hides_full_flights(self):
        day = timezone.localtime(self.out.departure).date()
        self.assertEqual(services.search_flights("DLA", "NSI", day, 3).count(), 1)
        self.book(3, inbound=False)
        self.assertEqual(services.search_flights("DLA", "NSI", day, 1).count(), 0)

    def test_incompatible_return_rejected(self):
        early = Flight.objects.create(number="QC9", origin=self.back.origin, destination=self.back.destination,
                                      departure=self.out.departure - timedelta(hours=5),
                                      arrival=self.out.departure - timedelta(hours=4), price_xaf=1, seats_total=5)
        with self.assertRaises(services.BookingError):
            services.create_booking(outbound_id=self.out.pk, inbound_id=early.pk, passengers=PAX,
                                    email="a@b.cm", phone="+237600000000")


class ViewTests(TestCase):
    def setUp(self):
        self.out, self.back = make_flights(seats=4)
        self.day = timezone.localtime(self.out.departure).date().isoformat()
        self.rday = timezone.localtime(self.back.departure).date().isoformat()

    def test_airports_api_accent_insensitive(self):
        data = self.client.get(reverse("booking:airports_api"), {"q": "yaounde"}).json()
        self.assertEqual([a["code"] for a in data["results"]], ["NSI"])
        data = self.client.get(reverse("booking:airports_api"), {"exclude": "DLA"}).json()
        self.assertEqual([a["code"] for a in data["results"]], ["NSI"])

    def test_dates_api_has_no_duplicates_with_two_flights_same_day(self):
        Flight.objects.create(number="QC103", origin=self.out.origin, destination=self.out.destination,
                              departure=self.out.departure + timedelta(hours=5),
                              arrival=self.out.departure + timedelta(hours=6), price_xaf=50000, seats_total=4)
        data = self.client.get(reverse("booking:dates_api"), {"origin": "DLA", "destination": "NSI"}).json()
        self.assertEqual(data["dates"], [self.day])

    def test_dates_api(self):
        data = self.client.get(reverse("booking:dates_api"), {"origin": "DLA", "destination": "NSI"}).json()
        self.assertEqual(data["dates"], [self.day])
        data = self.client.get(reverse("booking:dates_api"), {"origin": "DLA", "destination": "DLA"}).json()
        self.assertEqual(data["dates"], [])

    def params(self, **kw):
        p = dict(trip="round", origin="DLA", destination="NSI", depart=self.day, **{"return": self.rday}, adults=2, currency="XAF")
        p.update(kw)
        return p

    def test_results_page_lists_flights(self):
        r = self.client.get(reverse("booking:results"), self.params())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "QC101"); self.assertContains(r, "QC102")

    def test_results_validation(self):
        r = self.client.get(reverse("booking:results"), self.params(destination="DLA"))
        self.assertEqual(r.status_code, 400)
        r = self.client.get(reverse("booking:results"), self.params(adults=12))
        self.assertEqual(r.status_code, 400)

    def test_full_flow_and_lookup(self):
        data = {"out": self.out.pk, "in": self.back.pk, "adults": 2, "currency": "XAF",
                "first_name_0": "Jean", "last_name_0": "Mbarga", "first_name_1": "Aïcha", "last_name_1": "Mbarga",
                "email": "jean@example.cm", "phone": "+237 655 00 11 22"}
        self.assertEqual(self.client.get(reverse("booking:checkout"), data).status_code, 200)
        r = self.client.post(reverse("booking:checkout"), data)
        self.assertEqual(r.status_code, 302)
        b = Booking.objects.get()
        self.assertEqual(self.client.get(r["Location"]).status_code, 200)
        self.out.refresh_from_db()
        self.assertEqual(self.out.seats_available, 2)

        other = self.client_class()  # nouveau visiteur : accès refusé sans vérification
        self.assertEqual(other.get(reverse("booking:detail", args=[b.pnr])).status_code, 302)
        hdr = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        bad = other.post(reverse("booking:manage_lookup"), {"pnr": b.pnr, "last_name": "Dupont"}, **hdr)
        self.assertEqual(bad.status_code, 404)
        good = other.post(reverse("booking:manage_lookup"), {"pnr": b.pnr.lower(), "last_name": "MBARGA"}, **hdr)
        self.assertEqual(good.json()["ok"], True)
        self.assertEqual(other.get(good.json()["url"]).status_code, 200)

    def test_lookup_rate_limit(self):
        hdr = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        codes = [self.client.post(reverse("booking:manage_lookup"), {"pnr": "ABCDEF", "last_name": "x1"}, **hdr).status_code
                 for _ in range(8)]
        self.assertEqual(codes[-1], 429)

    def test_checkout_rejects_bad_names(self):
        data = {"out": self.out.pk, "adults": 1, "currency": "XAF", "first_name_0": "J3an", "last_name_0": "",
                "email": "nope", "phone": "12"}
        r = self.client.post(reverse("booking:checkout"), data)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertContains(r, "Adresse e-mail invalide")
