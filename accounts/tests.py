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
        from django.contrib.auth.models import Group
        agent = get_user_model().objects.create_user("agent@iba.test", password="correct-horse-battery")
        agent.groups.add(Group.objects.get(name="Agent"))
        response = self.client.post("/console/login/", {"username": "AGENT@iba.test",
                                                        "password": "correct-horse-battery"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)


class CompanyTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.boss = User.objects.create_superuser("boss@iba.test", "pw-not-used-12")
        self.member = User.objects.create_user("compta@client.test", password="correct-horse-battery")
        self.client.force_login(self.boss)

    def _company_form(self, **extra):
        data = {
            "name": "Société Test SARL", "tax_number": "M0123", "is_active": "on",
            "billing_email": "factures@client.test", "phone": "", "address": "",
            "credit_limit_xaf": "500000", "billing_cycle": "FORTNIGHT", "payment_terms_days": "15",
            "members-TOTAL_FORMS": "1", "members-INITIAL_FORMS": "0",
            "members-MIN_NUM_FORMS": "0", "members-MAX_NUM_FORMS": "1000",
            "members-0-user": str(self.member.pk), "members-0-role": "MANAGER", "members-0-is_active": "on",
        }
        data.update(extra)
        return data

    def test_staff_create_company_with_member_and_it_is_audited(self):
        from core.models import AuditLog

        from .models import Company
        from .services import active_membership
        response = self.client.post("/gestion-iba/accounts/company/add/", self._company_form())
        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and
                         response.context["adminform"].form.errors)
        company = Company.objects.get()
        self.assertEqual(company.credit_limit_xaf, 500000)
        membership = active_membership(self.member)
        self.assertEqual((membership.company, membership.role), (company, "MANAGER"))
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertTrue({"company.created", "companymember.created"} <= actions)
        self.assertNotIn("password", str(list(AuditLog.objects.values_list("changes", flat=True))))

    def test_change_records_only_changed_fields(self):
        from core.models import AuditLog

        from .models import Company
        company = Company.objects.create(name="Old", billing_email="f@client.test")
        data = self._company_form(name="New name", credit_limit_xaf="0", billing_cycle="MONTH",
                                  **{"members-TOTAL_FORMS": "0"})
        self.client.post(f"/gestion-iba/accounts/company/{company.pk}/change/", data)
        entry = AuditLog.objects.get(action="company.updated")
        self.assertEqual(entry.changes["before"]["name"], "Old")
        self.assertEqual(entry.changes["after"]["name"], "New name")
        self.assertNotIn("is_active", entry.changes["after"])

    def test_user_has_one_active_company_at_most(self):
        from .models import Company, CompanyMember
        a = Company.objects.create(name="A", billing_email="a@x.test")
        b = Company.objects.create(name="B", billing_email="b@x.test")
        CompanyMember.objects.create(user=self.member, company=a)
        CompanyMember.objects.create(user=self.member, company=b, is_active=False)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CompanyMember.objects.filter(company=b).update(is_active=True)   # second active company

    def test_inactive_company_gives_no_membership(self):
        from .models import Company, CompanyMember
        from .services import active_membership
        company = Company.objects.create(name="A", billing_email="a@x.test", is_active=False)
        CompanyMember.objects.create(user=self.member, company=company)
        self.assertIsNone(active_membership(self.member))
