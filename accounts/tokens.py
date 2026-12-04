"""Signed e-mail confirmation links (no database table needed)."""
from django.core import signing

SALT = "accounts.confirm-email"
MAX_AGE = 3 * 24 * 3600   # 3 days


def make_confirmation_token(user):
    return signing.dumps({"u": user.pk, "e": user.email}, salt=SALT, compress=True)


def read_confirmation_token(token):
    """(user_pk, email) from a valid token, or None if it is tampered with or older than 3 days."""
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature:          # includes SignatureExpired
        return None
    if not isinstance(data, dict) or "u" not in data or "e" not in data:
        return None
    return data["u"], data["e"]
