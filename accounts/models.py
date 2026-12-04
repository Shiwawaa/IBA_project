from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


def normalize_email(email):
    """One spelling per address: trimmed and lower-case (Gmail etc. ignore case in practice)."""
    return (email or "").strip().lower()


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        email = normalize_email(email)
        if not email:
            raise ValueError("L'adresse e-mail est obligatoire.")
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True)
        return self._create_user(email, password, **extra)

    def get_by_natural_key(self, email):
        return self.get(email=normalize_email(email))


class User(AbstractUser):
    """IBA user (customer or staff). Logs in with the e-mail address; there is no username."""

    username = None
    email = models.EmailField("Adresse e-mail", unique=True)
    email_verified_at = models.DateTimeField(
        "E-mail confirmé le", null=True, blank=True,
        help_text="Vide tant que le client n'a pas cliqué sur le lien de confirmation.")

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"

    def __str__(self):
        return self.email

    def clean(self):
        super().clean()
        self.email = normalize_email(self.email)

    def save(self, *args, **kwargs):
        self.email = normalize_email(self.email)
        super().save(*args, **kwargs)


class CustomerProfile(models.Model):
    """Contact details of a customer (individual or company member). Staff need none."""

    class Language(models.TextChoices):
        FR = "fr", "Français"
        EN = "en", "English"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile", verbose_name="Utilisateur")
    phone = models.CharField("Téléphone", max_length=30, blank=True)
    preferred_language = models.CharField("Langue", max_length=2, choices=Language.choices, default=Language.FR)

    class Meta:
        verbose_name = "profil client"
        verbose_name_plural = "profils clients"

    def __str__(self):
        return str(self.user)


class Company(models.Model):
    """A corporate customer. Created by IBA staff only; its members book (and later buy on credit)."""

    class BillingCycle(models.TextChoices):
        FORTNIGHT = "FORTNIGHT", "Tous les 15 jours"
        MONTH = "MONTH", "Tous les mois"

    name = models.CharField("Raison sociale", max_length=150)
    tax_number = models.CharField("NIU (numéro contribuable)", max_length=30, blank=True)
    billing_email = models.EmailField("E-mail de facturation")
    phone = models.CharField("Téléphone", max_length=30, blank=True)
    address = models.TextField("Adresse", blank=True)
    credit_limit_xaf = models.PositiveBigIntegerField(
        "Plafond de crédit (XAF)", default=0, help_text="0 = pas d'achat à crédit (paiement immédiat).")
    billing_cycle = models.CharField("Facturation", max_length=10, choices=BillingCycle.choices,
                                     default=BillingCycle.MONTH)
    payment_terms_days = models.PositiveSmallIntegerField("Délai de paiement (jours)", default=15)
    is_active = models.BooleanField("Active", default=True)
    created_at = models.DateTimeField("Créée le", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "entreprise cliente"
        verbose_name_plural = "entreprises clientes"

    def __str__(self):
        return self.name


class CompanyMember(models.Model):
    """Link between a user and the company they book for. A user has at most one active company."""

    class Role(models.TextChoices):
        MANAGER = "MANAGER", "Responsable (voit toutes les réservations et factures)"
        BOOKER = "BOOKER", "Réservations (voit seulement les siennes)"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships", verbose_name="Utilisateur")
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="members", verbose_name="Entreprise")
    role = models.CharField("Rôle", max_length=10, choices=Role.choices, default=Role.BOOKER)
    is_active = models.BooleanField("Actif", default=True)
    created_at = models.DateTimeField("Ajouté le", auto_now_add=True)

    class Meta:
        verbose_name = "membre d'entreprise"
        verbose_name_plural = "membres d'entreprise"
        constraints = [
            models.UniqueConstraint(fields=["user", "company"], name="one_membership_per_company"),
            models.UniqueConstraint(fields=["user"], condition=models.Q(is_active=True),
                                    name="one_active_company_per_user"),
        ]

    def __str__(self):
        return f"{self.user} — {self.company}"
