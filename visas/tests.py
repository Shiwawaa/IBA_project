import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from payments import services as payment_services
from payments.models import PaymentMethod
from travel.models import Country, EntryRule, RequiredDocument

from . import services
from .models import VisaApplication

PDF = b"%PDF-1.4\n%visa\n"
S = VisaApplication.Status


def pdf(name="doc.pdf"):
    return SimpleUploadedFile(name, PDF, content_type="application/pdf")


class VisaTestCase(TestCase):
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
        self.country = Country.objects.create(code="TR", name_fr="Turquie", name_en="Türkiye", published=True)
        self.rule = EntryRule.objects.create(country=self.country, nationality="CM", regime="E_VISA",
                                             iba_fee_xaf=25000, processing_days=5)
        self.passport = RequiredDocument.objects.create(rule=self.rule, label_fr="Passeport", label_en="Passport")
        self.photo = RequiredDocument.objects.create(rule=self.rule, label_fr="Photo", label_en="Photo")
        RequiredDocument.objects.create(rule=self.rule, label_fr="Lettre", label_en="Letter", mandatory=False)
        self.customer = get_user_model().objects.create_user("awa@example.cm", password="pw-not-used-123")
        self.om = PaymentMethod.objects.get(kind="OM")
        self.om.is_active = True
        self.om.save()
        today = timezone.localdate()
        self.dates = {"travel_from": today + timedelta(days=30), "travel_to": today + timedelta(days=40)}

    def create(self):
        return services.create_application(self.customer, self.rule, first_name="Awa", last_name="Ngono",
                                           **self.dates)

    def complete(self, app):
        services.upload_document(app, self.passport, pdf())
        services.upload_document(app, self.photo, pdf())
        services.accept_conditions(app)
        return app

    def pay(self, app):
        return payment_services.declare_visa_payment(app, self.om, reference="OM-77", proof=pdf())


class WorkflowTests(VisaTestCase):
    def test_only_published_rules_with_a_fee_are_available(self):
        self.assertIn(self.rule, services.available_rules())
        self.rule.iba_fee_xaf = None
        self.rule.save()
        with self.assertRaises(services.VisaError):
            self.create()

    def test_cannot_pay_before_documents_and_conditions(self):
        app = self.create()
        with self.assertRaises(payment_services.PaymentError):
            self.pay(app)                                         # documents missing
        services.upload_document(app, self.passport, pdf())
        services.upload_document(app, self.photo, pdf())
        with self.assertRaises(payment_services.PaymentError):
            self.pay(app)                                         # conditions not accepted
        services.accept_conditions(app)
        payment = self.pay(app)
        app.refresh_from_db()
        self.assertEqual((app.status, payment.amount_xaf), (S.PAYMENT, 25000))

    def test_replacing_a_document_keeps_one_file(self):
        app = self.create()
        services.upload_document(app, self.passport, pdf())
        services.upload_document(app, self.passport, pdf())
        self.assertEqual(app.documents.filter(required=self.passport).count(), 1)

    def test_confirmed_payment_submits_rejected_payment_returns_to_draft(self):
        app = self.complete(self.create())
        payment_services.reject_payment(self.pay(app), reason="Pas de versement")
        app.refresh_from_db()
        self.assertEqual((app.status, app.customer_message), (S.DRAFT, "Pas de versement"))
        confirmed = payment_services.confirm_payment(self.pay(app))
        app.refresh_from_db()
        self.assertEqual(app.status, S.SUBMITTED)
        self.assertTrue(confirmed.receipt_number.startswith("RC-"))

    def test_staff_steps_and_documents_requested_round_trip(self):
        app = self.complete(self.create())
        payment_services.confirm_payment(self.pay(app))
        with self.assertRaises(services.VisaError):
            services.change_status(app, S.DOCS_REQUESTED, message="")        # a message is required
        services.change_status(app, S.DOCS_REQUESTED, message="Photo floue, merci d'en renvoyer une.")
        app.refresh_from_db()
        self.assertTrue(app.editable_by_customer)
        services.upload_document(app, self.photo, pdf())
        services.change_status(app, S.SUBMITTED)
        services.change_status(app, S.FILED)
        with self.assertRaises(services.VisaError):
            services.change_status(app, S.GRANTED)                           # visa file required
        services.change_status(app, S.GRANTED, visa_file=pdf("visa.pdf"))
        app.refresh_from_db()
        self.assertEqual(app.status, S.GRANTED)
        self.assertTrue(app.visa_file.name.startswith("visas-granted/"))
        with self.assertRaises(services.VisaError):
            services.change_status(app, S.REFUSED, message="trop tard")       # final

    def test_no_change_once_paid(self):
        app = self.complete(self.create())
        self.pay(app)
        app.refresh_from_db()
        with self.assertRaises(services.VisaError):
            services.upload_document(app, self.passport, pdf())


class PageTests(VisaTestCase):
    def test_public_list_and_country_page_with_disclaimer(self):
        from django.urls import reverse
        Country.objects.create(code="ZZ", name_fr="Pays caché", name_en="Hidden", published=False)
        page = self.client.get(reverse("visas:list"))
        self.assertContains(page, "Turquie")
        self.assertNotContains(page, "Pays caché")
        self.assertContains(page, "ne garantit pas")
        country = self.client.get(reverse("visas:country", args=["tr"]))
        self.assertContains(country, "Faire ma demande avec IBA")
        self.assertContains(country, "Passeport")
        self.assertContains(country, "pas remboursables")
        self.assertEqual(self.client.get(reverse("visas:country", args=["ZZ"])).status_code, 404)

    def test_full_customer_journey(self):
        from django.core import mail
        from django.urls import reverse
        self.client.force_login(self.customer)
        response = self.client.post(reverse("visas:new", args=[self.rule.pk]), {
            "first_name": "Awa", "last_name": "Ngono", "travel_from": self.dates["travel_from"].isoformat(),
            "travel_to": self.dates["travel_to"].isoformat(), "booking": ""})
        app = VisaApplication.objects.get()
        url = reverse("visas:application", args=[app.reference])
        self.assertRedirects(response, url)
        self.assertNotContains(self.client.get(url), "J'ai payé")                    # documents missing
        for doc in (self.passport, self.photo):
            self.client.post(reverse("visas:upload", args=[app.reference, doc.pk]), {"file": pdf()})
        pay = {"method": self.om.pk, "reference": "OM-1", "proof": pdf("recu.pdf")}
        self.client.post(url, pay)                                                   # box not ticked
        app.refresh_from_db()
        self.assertEqual(app.status, S.DRAFT)
        pay["proof"], pay["accept"] = pdf("recu.pdf"), "on"
        self.client.post(url, pay)
        app.refresh_from_db()
        self.assertEqual((app.status, app.consent_version), (S.PAYMENT, services.CONSENT_VERSION))
        with self.captureOnCommitCallbacks(execute=True):
            payment_services.confirm_payment(app.payments.get())
        self.assertIn(app.reference, mail.outbox[-1].subject)
        with self.captureOnCommitCallbacks(execute=True):
            services.change_status(app, S.GRANTED, visa_file=pdf("visa.pdf"))
        page = self.client.get(url)
        self.assertContains(page, reverse("visas:granted_visa", args=[app.reference]))
        download = self.client.get(reverse("visas:granted_visa", args=[app.reference]))
        self.assertEqual(b"".join(download.streaming_content), PDF)
        download.close()

    def test_other_customer_cannot_see_or_change_an_application(self):
        from django.urls import reverse
        app = self.create()
        other = get_user_model().objects.create_user("other@example.cm", password="pw-not-used-123")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("visas:application", args=[app.reference])).status_code, 404)
        self.client.post(reverse("visas:upload", args=[app.reference, self.passport.pk]), {"file": pdf()})
        self.assertEqual(app.documents.count(), 0)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("visas:application", args=[app.reference])).status_code, 302)


class ConsoleTests(VisaTestCase):
    def setUp(self):
        super().setUp()
        from django.contrib.auth.models import Group
        self.app = self.complete(self.create())
        payment_services.confirm_payment(self.pay(self.app))
        self.agent = get_user_model().objects.create_user("agent@iba.test", password="pw-not-used-123")
        self.agent.groups.add(Group.objects.get(name="Agent"))

    def test_agent_processes_an_application(self):
        from django.urls import reverse
        url = reverse("console:visa_detail", args=[self.app.reference])
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.agent)
        self.assertContains(self.client.get(reverse("console:visas")), self.app.reference)
        doc = self.app.documents.first()
        response = self.client.get(reverse("console:visa_document", args=[self.app.reference, doc.pk]))
        self.assertEqual(b"".join(response.streaming_content), PDF)
        response.close()
        self.client.post(url, {"action": "docs", "message": ""})
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.SUBMITTED)                       # message required
        self.client.post(url, {"action": "filed", "message": ""})
        self.client.post(url, {"action": "granted", "message": "Bon voyage", "visa_file": pdf("visa.pdf")})
        self.app.refresh_from_db()
        self.assertEqual((self.app.status, self.app.customer_message), (S.GRANTED, "Bon voyage"))
        self.client.post(url, {"action": "note", "staff_note": "Dossier déposé au consulat le 3."})
        self.app.refresh_from_db()
        self.assertIn("consulat", self.app.staff_note)

    def test_fake_visa_file_is_refused(self):
        from django.urls import reverse
        self.client.force_login(self.agent)
        url = reverse("console:visa_detail", args=[self.app.reference])
        self.client.post(url, {"action": "granted", "visa_file": SimpleUploadedFile("v.pdf", b"<html>",
                                                                                  content_type="application/pdf")})
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.SUBMITTED)


class ConsolePaymentPageTests(VisaTestCase):
    def test_visa_fee_payment_page_and_queue_render(self):
        from django.contrib.auth.models import Group
        from django.urls import reverse
        app = self.complete(self.create())
        payment = self.pay(app)
        accountant = get_user_model().objects.create_user("compta@iba.test", password="pw-not-used-123")
        accountant.groups.add(Group.objects.get(name="Comptabilité"))
        self.client.force_login(accountant)
        self.assertContains(self.client.get(reverse("console:payments")), app.reference)
        self.assertContains(self.client.get(reverse("console:payment_detail", args=[payment.pk])), "demande de visa")
        self.client.post(reverse("console:payment_confirm", args=[payment.pk]), {"note": ""})
        app.refresh_from_db()
        self.assertEqual(app.status, S.SUBMITTED)
