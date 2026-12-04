import re

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from core.permissions import is_staff_member

from .models import normalize_email

PHONE_RE = re.compile(r"^\+?[0-9 ]{8,20}$")


class CustomerAuthenticationForm(AuthenticationForm):
    """Log in with the e-mail address. Customers must have confirmed it first (staff need not)."""

    username = forms.EmailField(label=_("Adresse e-mail"),
                                widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}))

    def clean_username(self):
        return normalize_email(self.cleaned_data.get("username"))

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.email_verified_at is None and not is_staff_member(user):
            # Only reached with the right password, so this reveals nothing to a stranger.
            raise ValidationError(
                format_html('{} <a href="{}">{}</a>',
                            _("Confirmez d'abord votre adresse e-mail grâce au lien reçu par e-mail."),
                            reverse("accounts:resend_confirmation"), _("Recevoir un nouveau lien")),
                code="email_not_verified")


class SignUpForm(forms.Form):
    email = forms.EmailField(label=_("Adresse e-mail"), max_length=254)
    first_name = forms.CharField(label=_("Prénom"), max_length=60)
    last_name = forms.CharField(label=_("Nom"), max_length=60)
    phone = forms.CharField(label=_("Téléphone"), max_length=30)
    password1 = forms.CharField(label=_("Mot de passe"), strip=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label=_("Confirmez le mot de passe"), strip=False, widget=forms.PasswordInput)

    def clean_email(self):
        return normalize_email(self.cleaned_data["email"])

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not PHONE_RE.match(phone):
            raise ValidationError(_("Numéro de téléphone invalide (8 à 20 chiffres, « + » autorisé)."))
        return phone

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", _("Les deux mots de passe ne sont pas identiques."))
        elif p1:
            from .models import User
            candidate = User(email=data.get("email", ""), first_name=data.get("first_name", ""),
                             last_name=data.get("last_name", ""))
            try:
                password_validation.validate_password(p1, candidate)
            except ValidationError as exc:
                self.add_error("password1", exc)
        return data


class EmailOnlyForm(forms.Form):
    email = forms.EmailField(label=_("Adresse e-mail"), max_length=254)

    def clean_email(self):
        return normalize_email(self.cleaned_data["email"])


class ClaimBookingForm(forms.Form):
    pnr = forms.CharField(label=_("Numéro de réservation"), max_length=10)
    last_name = forms.CharField(label=_("Nom d'un passager"), max_length=60)


class ProfileForm(forms.Form):
    first_name = forms.CharField(label=_("Prénom"), max_length=60)
    last_name = forms.CharField(label=_("Nom"), max_length=60)
    phone = forms.CharField(label=_("Téléphone"), max_length=30)
    preferred_language = forms.ChoiceField(label=_("Langue"), choices=[("fr", "Français"), ("en", "English")])

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not PHONE_RE.match(phone):
            raise ValidationError(_("Numéro de téléphone invalide (8 à 20 chiffres, « + » autorisé)."))
        return phone
