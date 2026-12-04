"""Development settings: only when DJANGO_ENV=dev (for example in the local .env file)."""
import sys

from django.utils.csp import CSP

from .base import *  # noqa: F403
from .base import PAYMENT_PROVIDERS, SECURE_CSP

DEBUG = True
SECRET_KEY = "django-insecure-dev-only-never-used-in-production"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]

# Allow Django to load inside VS Code / Claude preview iframes during local development.
X_FRAME_OPTIONS = "SAMEORIGIN"
SECURE_CSP = {**SECURE_CSP, "frame-ancestors": [CSP.SELF]}

# Tests only: a fast password hasher (the real, deliberately slow one stays everywhere else).
if len(sys.argv) > 1 and sys.argv[1] == "test":
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Simulated online payment provider, to try the whole online flow without any contract (never in production).
PAYMENT_PROVIDERS = {**PAYMENT_PROVIDERS, "test": {"secret": "dev-only-not-secret"}}
