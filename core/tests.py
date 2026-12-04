import shutil
import tempfile
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .storage import private_file_response, private_storage, private_upload_to, validate_upload

PDF = b"%PDF-1.7\n%test\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


class ValidateUploadTests(TestCase):
    def test_accepts_real_pdf_and_png(self):
        validate_upload(SimpleUploadedFile("proof.PDF", PDF))
        validate_upload(SimpleUploadedFile("passport.png", PNG))

    def test_rejects_wrong_extension(self):
        with self.assertRaises(ValidationError):
            validate_upload(SimpleUploadedFile("script.html", b"<script>"))

    def test_rejects_disguised_file(self):
        with self.assertRaises(ValidationError):
            validate_upload(SimpleUploadedFile("fake.pdf", b"MZ\x90\x00 not a pdf"))

    def test_rejects_too_big(self):
        with self.assertRaises(ValidationError):
            validate_upload(SimpleUploadedFile("big.pdf", PDF + b"0" * 100), max_bytes=50)

    def test_upload_name_does_not_keep_customer_filename(self):
        name = private_upload_to("proofs")(None, "Passeport Jean Mbarga.PDF")
        self.assertTrue(name.startswith("proofs/"))
        self.assertTrue(name.endswith(".pdf"))
        self.assertNotIn("Mbarga", name)


class PrivateStorageTests(TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def test_private_files_have_no_public_url_and_are_streamed(self):
        storages = {
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                        "OPTIONS": {"location": self.root, "base_url": None}},
        }
        with override_settings(STORAGES=storages):
            storage = private_storage()
            name = storage.save("proofs/x.pdf", ContentFile(PDF))
            response = private_file_response(SimpleNamespace(storage=storage, name=name))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), PDF)
            self.assertIn("no-store", response["Cache-Control"])
            response.close()

    def test_without_private_storage_nothing_is_saved(self):
        from django.core.exceptions import ImproperlyConfigured
        storages = {
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        }
        with override_settings(STORAGES=storages), self.assertRaises(ImproperlyConfigured):
            private_storage()


class AuditLogTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user("agent@iba.test", password="correct-horse-battery")

    def test_entries_cannot_be_edited_or_deleted(self):
        from .audit import record
        from .models import AuditLog
        entry = record("test.action", self.user, actor=self.user, after={"x": 1})
        entry.action = "changed"
        with self.assertRaises(PermissionError):
            entry.save()
        with self.assertRaises(PermissionError):
            entry.delete()
        with self.assertRaises(PermissionError):
            AuditLog.objects.all().delete()
        with self.assertRaises(PermissionError):
            AuditLog.objects.update(action="x")
        self.assertEqual(AuditLog.objects.get().action, "test.action")

    def test_login_success_and_failure_are_recorded(self):
        from .models import AuditLog
        self.client.post("/console/login/", {"username": "agent@iba.test", "password": "wrong-password"})
        self.client.post("/console/login/", {"username": "agent@iba.test", "password": "correct-horse-battery"})
        actions = list(AuditLog.objects.order_by("id").values_list("action", "actor_label"))
        self.assertEqual(actions, [("auth.login_failed", "agent@iba.test"), ("auth.login", "agent@iba.test")])
        self.assertNotIn("password", str(AuditLog.objects.values_list("changes", flat=True)))

    def test_admin_cannot_add_edit_or_delete_entries(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        from .audit import record
        entry = record("test.action", actor=self.user)
        self.client.force_login(get_user_model().objects.create_superuser("boss@iba.test", "pw-not-used-12"))
        self.assertEqual(self.client.get(reverse("admin:core_auditlog_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:core_auditlog_add")).status_code, 403)
        delete = reverse("admin:core_auditlog_delete", args=[entry.pk])
        self.assertEqual(self.client.post(delete, {"post": "yes"}).status_code, 403)


class LoginProtectionTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        get_user_model().objects.create_user("agent@iba.test", password="correct-horse-battery")

    def test_five_failures_block_even_the_right_password(self):
        for _ in range(5):
            self.client.post("/console/login/", {"username": "agent@iba.test", "password": "wrong"})
        response = self.client.post(
            "/console/login/", {"username": "Agent@IBA.test", "password": "correct-horse-battery"})
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "15 minutes", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_same_message_for_unknown_user_and_wrong_password(self):
        unknown = self.client.post("/console/login/", {"username": "nobody@iba.test", "password": "x"})
        wrong = self.client.post("/console/login/", {"username": "agent@iba.test", "password": "x"})
        self.assertEqual(unknown.status_code, wrong.status_code)
        self.assertEqual(unknown.context["form"].errors, wrong.context["form"].errors)

    def test_admin_is_not_at_the_default_address(self):
        from django.conf import settings
        self.assertNotEqual(settings.ADMIN_URL, "admin/")
        self.assertEqual(self.client.get("/admin/").status_code, 404)
        self.assertEqual(self.client.get("/" + settings.ADMIN_URL).status_code, 302)  # to the admin login
