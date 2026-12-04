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
        clean.pop("DATABASE_URL", None)
        clean.pop("POSTGRES_URL", None)
        clean.update({"DATABASE_URL": "postgresql://user:pw@localhost:5432/iba"}, **env)
        clean["DJANGO_SETTINGS_MODULE"] = "config.settings"
        code = "import django; django.setup(); from django.conf import settings; print(settings.DEBUG)"
        return subprocess.run([sys.executable, "-c", code], env=clean, capture_output=True, text=True,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def test_production_without_secret_key_refuses_to_start(self):
        result = self._load(DJANGO_ENV="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("IBA_SECRET_KEY", result.stderr)

    def test_production_without_postgres_refuses_to_start(self):
        result = self._load(DJANGO_ENV="", IBA_SECRET_KEY="test-key-not-secret", DATABASE_URL="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DATABASE_URL", result.stderr)

    def test_dev_is_opt_in(self):
        self.assertEqual(self._load(DJANGO_ENV="dev").stdout.strip(), "True")

    def test_vercel_forces_production_even_with_dev_flag(self):
        result = self._load(DJANGO_ENV="dev", VERCEL="1", IBA_SECRET_KEY="test-key-not-secret")
        self.assertEqual(result.stdout.strip(), "False")


class SiteContentFixtureTests(TestCase):
    def test_fixture_loads_into_an_empty_database(self):
        from django.core.management import call_command

        from .models import ContactMessage, Service
        call_command("loaddata", "site_content", verbosity=0)
        self.assertEqual(Service.objects.count(), 9)
        self.assertEqual(ContactMessage.objects.count(), 0)   # no customer data in the fixture


class IconFontTests(TestCase):
    def test_every_icon_used_in_templates_is_in_the_font_subset(self):
        """The icon font only contains TEMPLATE_ICONS: a missing name shows as plain text (e.g. "ADD_CIRCLE")."""
        import re
        from pathlib import Path

        from django.conf import settings

        from .context_processors import TEMPLATE_ICONS
        used = set()
        for app in ("website", "booking", "accounts", "console", "core"):
            for path in (Path(settings.BASE_DIR) / app).rglob("*.html"):
                used |= set(re.findall(r'material-symbols-rounded"[^>]*>([a-z_]+)<', path.read_text(encoding="utf-8")))
        self.assertEqual(used - TEMPLATE_ICONS, set())


class HelpBubbleTests(TestCase):
    def setUp(self):
        from booking.tests import make_flights
        self.out, self.back = make_flights(seats=3)

    def test_idle_help_on_forms_only(self):
        from django.urls import reverse
        checkout = self.client.get(reverse("booking:checkout"), {"out": self.out.pk, "adults": 1})
        self.assertContains(checkout, 'id="iba-help"')
        self.assertContains(checkout, 'data-idle="90"')
        self.assertContains(self.client.get("/"), 'data-idle="0"')

    def test_no_flight_found_shows_help_at_once(self):
        from datetime import timedelta

        from django.urls import reverse
        from django.utils import timezone
        day = timezone.localtime(self.out.departure).date()
        params = {"trip": "oneway", "origin": "DLA", "destination": "NSI", "adults": 1, "currency": "XAF"}
        found = self.client.get(reverse("booking:results"), {**params, "depart": day.isoformat()})
        self.assertContains(found, 'data-now=""')
        empty = self.client.get(reverse("booking:results"), {**params, "depart": (day + timedelta(days=1)).isoformat()})
        self.assertContains(empty, 'data-now="1"')

    def test_no_bubble_without_whatsapp_number(self):
        from django.test import override_settings
        with override_settings(IBA_WHATSAPP=""):
            self.assertNotContains(self.client.get("/"), 'id="iba-help"')

    def test_bubble_carries_no_personal_data(self):
        """The WhatsApp text is built in the browser from the greeting + page title only."""
        from django.urls import reverse
        page = self.client.get(reverse("booking:checkout"), {"out": self.out.pk, "adults": 1}).content.decode()
        start = page.index('id="iba-help"')
        bubble = page[start:page.index("</aside>", start)]
        self.assertNotIn("@", bubble)
