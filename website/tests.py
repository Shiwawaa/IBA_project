from django.test import TestCase


class SecurityHeadersTests(TestCase):
    def test_content_security_policy_header_present(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        csp = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self' 'unsafe-inline'", csp)
        self.assertIn("style-src 'self' 'unsafe-inline' https://fonts.googleapis.com", csp)
        self.assertIn("font-src 'self' https://fonts.gstatic.com", csp)
        self.assertIn("frame-src 'self' https://www.google.com https://maps.google.com", csp)
        self.assertIn("object-src 'none'", csp)


class SettingsSelectionTests(TestCase):
    """Settings fail closed: production unless DJANGO_ENV=dev, and production needs a secret key."""

    def _load(self, **env):
        import os
        import subprocess
        import sys
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("DJANGO_ENV", "IBA_SECRET_KEY", "VERCEL", "IBA_PRODUCTION")}
        clean.update(env, IBA_SQLITE_IN_PLACE="1", DJANGO_SETTINGS_MODULE="config.settings")
        code = "import django; django.setup(); from django.conf import settings; print(settings.DEBUG)"
        return subprocess.run([sys.executable, "-c", code], env=clean, capture_output=True, text=True,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def test_production_without_secret_key_refuses_to_start(self):
        result = self._load(DJANGO_ENV="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("IBA_SECRET_KEY", result.stderr)

    def test_dev_is_opt_in(self):
        self.assertEqual(self._load(DJANGO_ENV="dev").stdout.strip(), "True")

    def test_vercel_forces_production_even_with_dev_flag(self):
        result = self._load(DJANGO_ENV="dev", VERCEL="1", IBA_SECRET_KEY="test-key-not-secret")
        self.assertEqual(result.stdout.strip(), "False")
