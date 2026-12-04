"""Authentication helpers shared by the login protection (axes) and the audit log."""
from .models import normalize_email


def axes_username(request, credentials):
    """Login forms post the e-mail in the "username" field; count Agent@x and agent@x together."""
    data = credentials if credentials else getattr(request, "POST", {})
    return normalize_email(data.get("username", ""))
