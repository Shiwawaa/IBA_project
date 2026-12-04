import re
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

PASSWORD = "correct-horse-battery-9"


def link_in(message):
    return re.search(r"https?://\S+", message.body).group(0)


def path_of(url):
    return re.sub(r"^https?://[^/]+", "", url)


class SignUpTests(TestCase):
    def signup(self, email="jean@example.cm", **extra):
        data = {"email": email, "first_name": "Jean", "last_name": "Mbarga", "phone": "+237 655 00 11 22",
                "password1": PASSWORD, "password2": PASSWORD}
        data.update(extra)
        return self.client.post(reverse("accounts:signup"), data)

    def login(self, email="jean@example.cm", password=PASSWORD):
        return self.client.post(reverse("accounts:login"), {"username": email, "password": password})

    def test_signup_confirm_then_login(self):
        response = self.signup()
        self.assertRedirects(response, reverse("accounts:signup_done"))
        user = get_user_model().objects.get(email="jean@example.cm")
        self.assertIsNone(user.email_verified_at)
        self.assertEqual(user.profile.phone, "+237 655 00 11 22")
        self.assertEqual(len(mail.outbox), 1)

        refused = self.login()                                   # not confirmed yet
        self.assertEqual(refused.status_code, 200)
        self.assertContains(refused, "Confirmez d")
        self.assertNotIn("_auth_user_id", self.client.session)

        self.client.get(path_of(link_in(mail.outbox[0])))
        user.refresh_from_db()
        self.assertIsNotNone(user.email_verified_at)
        self.assertRedirects(self.login(), reverse("accounts:dashboard"))

    def test_existing_address_gets_same_answer_and_owner_is_told(self):
        get_user_model().objects.create_user("jean@example.cm", password="another-password-1")
        response = self.signup(email="JEAN@example.cm")
        self.assertRedirects(response, reverse("accounts:signup_done"))
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("déjà", mail.outbox[0].subject)

    def test_tampered_or_expired_link_is_refused(self):
        self.signup()
        url = path_of(link_in(mail.outbox[0]))
        self.assertEqual(self.client.get(url[:-3] + "xyz/").status_code, 400)
        import time
        with mock.patch("time.time", return_value=time.time() + 4 * 24 * 3600):
            self.assertEqual(self.client.get(url).status_code, 400)
        self.assertIsNone(get_user_model().objects.get().email_verified_at)

    def test_weak_or_mismatched_passwords_are_refused(self):
        self.assertEqual(self.signup(password1="short", password2="short").status_code, 200)
        self.assertEqual(self.signup(password2="different-password-9").status_code, 200)
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_signup_is_rate_limited(self):
        for i in range(5):
            self.signup(email=f"user{i}@example.cm")
        self.assertEqual(self.signup(email="user6@example.cm").status_code, 429)
        self.assertEqual(get_user_model().objects.count(), 5)

    def test_staff_do_not_need_to_confirm(self):
        get_user_model().objects.create_superuser("boss@iba.test", PASSWORD)
        self.assertRedirects(self.login("boss@iba.test"), reverse("accounts:dashboard"))

    def test_my_space_requires_login(self):
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertRedirects(response, reverse("accounts:login") + "?next=" + reverse("accounts:dashboard"))


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("jean@example.cm", password="old-password-123")

    def test_unknown_and_known_addresses_get_the_same_page(self):
        unknown = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.cm"})
        known = self.client.post(reverse("accounts:password_reset"), {"email": "jean@example.cm"})
        self.assertRedirects(unknown, reverse("accounts:password_reset_done"))
        self.assertRedirects(known, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)

    def test_link_sets_password_confirms_email_and_works_once(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "jean@example.cm"})
        url = path_of(link_in(mail.outbox[0]))
        form_url = self.client.get(url, follow=True).redirect_chain[-1][0]
        response = self.client.post(form_url, {"new_password1": PASSWORD, "new_password2": PASSWORD})
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))
        self.assertIsNotNone(self.user.email_verified_at)
        again = self.client.get(url, follow=True)
        self.assertContains(again, "plus valable")


class InvitationTests(TestCase):
    def test_staff_invite_company_member_who_sets_a_password(self):
        from core.models import AuditLog

        from .models import Company, CompanyMember
        User = get_user_model()
        boss = User.objects.create_superuser("boss@iba.test", PASSWORD)
        member = User.objects.create_user("achats@client.test", password=None)
        self.assertFalse(member.has_usable_password())
        company = Company.objects.create(name="Client SARL", billing_email="f@client.test")
        membership = CompanyMember.objects.create(user=member, company=company)

        self.client.force_login(boss)
        self.client.post(reverse("admin:accounts_companymember_changelist"),
                         {"action": "send_invitation", "_selected_action": [membership.pk]})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Client SARL", mail.outbox[0].body)
        self.assertTrue(AuditLog.objects.filter(action="user.invited").exists())

        self.client.logout()
        url = path_of(link_in(mail.outbox[0]))
        form_url = self.client.get(url, follow=True).redirect_chain[-1][0]
        self.client.post(form_url, {"new_password1": PASSWORD, "new_password2": PASSWORD})
        response = self.client.post(reverse("accounts:login"), {"username": "achats@client.test",
                                                                "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:dashboard"))


class EnglishTests(TestCase):
    def test_pages_and_emails_follow_the_language(self):
        from django.conf import settings
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
        self.assertContains(self.client.get(reverse("accounts:signup")), "Create my account")
        self.client.post(reverse("accounts:signup"), {
            "email": "john@example.com", "first_name": "John", "last_name": "Doe", "phone": "+44 20 7946 0000",
            "password1": PASSWORD, "password2": PASSWORD})
        self.assertEqual(get_user_model().objects.get().profile.preferred_language, "en")
        self.assertEqual(mail.outbox[0].subject, "IBA — Confirm your email address")
        self.assertIn("Hello John,", mail.outbox[0].body)
