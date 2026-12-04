from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase


class UserModelTests(TestCase):
    def test_email_is_the_login_and_is_case_insensitive(self):
        User = get_user_model()
        user = User.objects.create_user("  Jean.Mbarga@Example.CM ", password="correct-horse-battery")
        self.assertEqual(user.email, "jean.mbarga@example.cm")
        self.assertEqual(User.objects.get_by_natural_key("JEAN.MBARGA@example.cm"), user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("jean.mbarga@EXAMPLE.cm", password="x")

    def test_superuser(self):
        boss = get_user_model().objects.create_superuser("boss@iba.test", "pw-not-used-12")
        self.assertTrue(boss.is_staff and boss.is_superuser)
        self.assertIsNone(boss.email_verified_at)

    def test_login_form_accepts_any_case(self):
        get_user_model().objects.create_user("agent@iba.test", password="correct-horse-battery")
        response = self.client.post("/console/login/", {"username": "AGENT@iba.test",
                                                        "password": "correct-horse-battery"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)
