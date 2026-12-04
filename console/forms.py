from django.contrib.auth.forms import AuthenticationForm

from core.permissions import is_staff_member


class StaffAuthenticationForm(AuthenticationForm):
    """Console login: customer accounts are refused with the usual "incorrect" message."""

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not is_staff_member(user):
            raise self.get_invalid_login_error()
