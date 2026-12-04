from django import forms
from django.contrib.auth.forms import AuthenticationForm

from core.permissions import is_staff_member


class StaffAuthenticationForm(AuthenticationForm):
    """Console login (e-mail + password): customer accounts are refused with the usual "incorrect" message."""

    username = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}))

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not is_staff_member(user):
            raise self.get_invalid_login_error()


class TicketForm(forms.Form):
    ticket = forms.FileField(label="Billet électronique (PDF, JPG ou PNG, 4 Mo maximum)")

    def clean_ticket(self):
        from core.storage import validate_upload
        uploaded = self.cleaned_data["ticket"]
        validate_upload(uploaded)
        return uploaded
