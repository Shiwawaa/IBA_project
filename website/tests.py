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
