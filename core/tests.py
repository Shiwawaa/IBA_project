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
