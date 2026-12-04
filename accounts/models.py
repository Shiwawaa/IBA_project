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
