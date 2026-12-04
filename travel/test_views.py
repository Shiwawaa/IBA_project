import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from booking import services as booking_services
from booking.access import SESSION_KEY
from booking.models import Airport, Flight
from core.models import AuditLog

from . import services
from .models import Country, EntryRule, TravelDocuments

PDF = b"%PDF-1.4\n%scan\n"


class NotebookPageTests(TestCase):
    def setUp(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        override = override_settings(STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                        "OPTIONS": {"location": root, "base_url": None}}})
        override.enable()
        self.addCleanup(override.disable)

        dla = Airport.objects.create(code="DLA", city="Douala", name="Douala", country="Cameroun", country_code="CM")
        cdg = Airport.objects.create(code="CDG", city="Paris", name="CDG", country="France", country_code="FR")
        from django.utils import timezone
        dep = (timezone.localtime() + timedelta(days=10)).replace(hour=10, minute=0, second=0, microsecond=0)
        out = Flight.objects.create(number="AF1", origin=dla, destination=cdg, departure=dep,
                                    arrival=dep + timedelta(hours=7), price_xaf=400000, seats_total=9)
        back = Flight.objects.create(number="AF2", origin=cdg, destination=dla, departure=dep + timedelta(days=7),
                                     arrival=dep + timedelta(days=7, hours=7), price_xaf=400000, seats_total=9)
        self.booking = booking_services.create_booking(
            outbound_id=out.pk, inbound_id=back.pk, passengers=[{"first_name": "Awa", "last_name": "Ngono"}],
            email="a@b.cm", phone="+237600000000")
        self.passenger = self.booking.passengers.get()
        self.france = Country.objects.create(code="FR", name_fr="France", name_en="France", currency="euro (EUR)",
                                             published=True, advice_fr="Prise électrique type E.")
        Country.objects.create(code="CM", name_fr="Cameroun", name_en="Cameroon")
        EntryRule.objects.create(country=self.france, nationality="CM", regime="EMBASSY")
        self.url = reverse("travel:notebook", args=[self.booking.pnr])
        self.arrival = timezone.localtime(out.arrival).date()
        self.leave = timezone.localtime(back.departure).date()

    def verify(self):
        session = self.client.session
        session[SESSION_KEY] = [self.booking.pnr]
        session.save()

    def post(self, **extra):
        prefix = f"p{self.passenger.pk}-"
        data = {"passenger": self.passenger.pk, prefix + "nationality": "CM",
                prefix + "passport_expires_on": "2031-01-01",
                prefix + "visa_valid_from": self.arrival.isoformat(),
                prefix + "visa_valid_until": self.leave.isoformat()}
        data.update({prefix + k: v for k, v in extra.items()})
        return self.client.post(self.url, data)

    def test_stranger_cannot_open_the_notebook(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.get(reverse("travel:printable", args=[self.booking.pnr])).status_code, 302)

    def test_red_until_fixed_then_printable(self):
        self.verify()
        page = self.client.get(self.url)
        self.assertContains(page, "nb-check--error")
        self.assertContains(page, "euro (EUR)")
        self.assertEqual(self.client.get(reverse("travel:printable", args=[self.booking.pnr])).status_code, 302)

        late = (self.arrival + timedelta(days=2)).isoformat()
        self.post(visa_valid_from=late)
        self.assertContains(self.client.get(self.url), "vous seriez refusé")

        self.post()
        self.client.post(reverse("travel:acknowledge", args=[self.booking.pnr]))
        data = services.notebook(self.booking)
        self.assertTrue(data["complete"], data["passengers"][0]["checks"])
        printable = self.client.get(reverse("travel:printable", args=[self.booking.pnr]))
        self.assertEqual(printable.status_code, 200)
        self.assertContains(printable, "Awa Ngono")

    def test_scan_needs_consent_and_is_stored_privately(self):
        self.verify()
        scan = SimpleUploadedFile("passeport.pdf", PDF, content_type="application/pdf")
        self.assertContains(self.post(passport_scan=scan), "consentement")
        self.assertFalse(TravelDocuments.objects.get(passenger=self.passenger).passport_scan)
        scan = SimpleUploadedFile("passeport.pdf", PDF, content_type="application/pdf")
        self.post(passport_scan=scan, consent="on")
        docs = TravelDocuments.objects.get(passenger=self.passenger)
        self.assertTrue(docs.passport_scan.name.startswith("passports/"))
        self.assertEqual(docs.consent_version, services.CONSENT_VERSION)
        entry = AuditLog.objects.get(action="travel.documents_updated")
        self.assertNotIn("2031", str(entry.changes))          # no personal data in the audit log

    def test_unpublished_country_shows_contact_iba(self):
        self.france.published = False
        self.france.save()
        self.verify()
        self.assertContains(self.client.get(self.url), "pas encore été vérifiées")

    def test_scans_are_deleted_after_the_retention_period(self):
        self.verify()
        self.post(passport_scan=SimpleUploadedFile("p.pdf", PDF, content_type="application/pdf"), consent="on")
        docs = TravelDocuments.objects.get(passenger=self.passenger)
        storage, name = docs.passport_scan.storage, docs.passport_scan.name
        self.assertEqual(services.purge_old_scans(today=self.leave + timedelta(days=5)), 0)
        self.assertEqual(services.purge_old_scans(today=self.leave + timedelta(days=60)), 1)
        docs.refresh_from_db()
        self.assertFalse(docs.passport_scan)
        self.assertIsNotNone(docs.scans_deleted_at)
        self.assertFalse(storage.exists(name))
        self.assertEqual(docs.passport_expires_on, date(2031, 1, 1))      # typed dates are kept


class ConsoleNotebookTests(NotebookPageTests):
    def test_staff_see_status_and_scans_customer_cannot(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        self.verify()
        self.post(passport_scan=SimpleUploadedFile("p.pdf", PDF, content_type="application/pdf"), consent="on")
        url = reverse("console:passenger_scan", args=[self.booking.pnr, self.passenger.pk, "passeport"])
        customer = get_user_model().objects.create_user("client@x.test", password="pw-not-used-123")
        self.client.force_login(customer)
        self.assertEqual(self.client.get(url).status_code, 403)
        agent = get_user_model().objects.create_user("agent@iba.test", password="pw-not-used-123")
        agent.groups.add(Group.objects.get(name="Agent"))
        self.client.force_login(agent)
        self.assertContains(self.client.get(reverse("console:booking_detail", args=[self.booking.pnr])), "à compléter")
        response = self.client.get(url)
        self.assertEqual(b"".join(response.streaming_content), PDF)
        response.close()
        self.assertTrue(AuditLog.objects.filter(action="travel.scan_viewed").exists())
