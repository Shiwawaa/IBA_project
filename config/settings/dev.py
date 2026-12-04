"""Development settings: only when DJANGO_ENV=dev (for example in the local .env file)."""
from django.utils.csp import CSP

from .base import *  # noqa: F403
from .base import SECURE_CSP

DEBUG = True
SECRET_KEY = "django-insecure-dev-only-never-used-in-production"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]

# Allow Django to load inside VS Code / Claude preview iframes during local development.
X_FRAME_OPTIONS = "SAMEORIGIN"
SECURE_CSP = {**SECURE_CSP, "frame-ancestors": [CSP.SELF]}
