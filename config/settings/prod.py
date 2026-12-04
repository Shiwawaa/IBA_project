"""Production settings: used by default, and always on Vercel.

List of variables to set: see .env.example and DEPLOIEMENT.md.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import BASE_DIR, DATABASE_URL, DATABASES, MIDDLEWARE, STORAGES

SECRET_KEY = os.environ.get("IBA_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "Variable d'environnement IBA_SECRET_KEY manquante (voir DEPLOIEMENT.md). "
        "Sur votre PC, ajoutez DJANGO_ENV=dev dans le fichier .env pour le mode développement.")
if not DATABASE_URL:
    # --- "Embedded SQLite" mode: the repository's db.sqlite3 file ships with the site. ---
    # On Vercel the disk is read-only; only /tmp is writable, and each instance
    # of the site starts from its own copy. So:
    #   - everything that is READ (services, airports, team…) comes from the committed db.sqlite3;
    #   - whatever is WRITTEN online is not preserved → the admin is disabled online
    #     (see config/urls.py): edit content locally, then commit db.sqlite3.
    SQLITE_SNAPSHOT = True
    _snapshot = BASE_DIR / "db.sqlite3"
    if not _snapshot.exists():
        raise ImproperlyConfigured(
            "db.sqlite3 introuvable : commitez-le (git add -f db.sqlite3) ou définissez DATABASE_URL (voir DEPLOIEMENT.md).")
    if os.environ.get("IBA_SQLITE_IN_PLACE") == "1":      # build.py: migrations on the shipped file
        DATABASES["default"]["NAME"] = _snapshot
    else:
        _runtime = Path("/tmp/iba-db.sqlite3")
        if not _runtime.exists():                        # one copy per instance, made at startup
            import shutil
            _partial = _runtime.with_suffix(f".{os.getpid()}.part")
            shutil.copyfile(_snapshot, _partial)
            os.replace(_partial, _runtime)               # atomic copy
        DATABASES["default"]["NAME"] = _runtime
    # Sessions in a signed cookie: they do not depend on the instance's database copy.
    SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"

# Allowed domains: those Vercel provides (production, branch, deployment addresses)
# + your custom domains in IBA_ALLOWED_HOSTS (comma-separated).
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("IBA_ALLOWED_HOSTS", "").split(",") if h.strip()]
for _var in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL", "VERCEL_URL"):
    if os.environ.get(_var):
        ALLOWED_HOSTS.append(os.environ[_var])
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if not h.startswith(".")]

# HTTPS
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600          # 1 hour to start; raise to 31536000 (1 year) once HTTPS is stable
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")   # only behind a proxy (nginx, host...)

# E-mails: the SMTP configuration is defined above from the environment
# variables (IBA_EMAIL, IBA_SMTP_USER, IBA_SMTP_PASSWORD…).

# Static files (CSS, JS, images, site video): Vercel runs collectstatic at build time
# and serves them from its CDN. WhiteNoise acts as a fallback if a /static/ request
# still reaches Django (it then reads directly from the app folders).
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
WHITENOISE_USE_FINDERS = True
# Private files: a PRIVATE S3-compatible bucket (e.g. a second, non-public Supabase bucket).
# Without it, nothing private can be stored online: core.storage refuses to save rather than
# writing to a disk that Vercel erases.
STORAGES = {k: v for k, v in STORAGES.items() if k != "private"}  # no local disk online
if os.environ.get("MEDIA_PRIVATE_S3_BUCKET"):
    STORAGES["private"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": os.environ["MEDIA_PRIVATE_S3_BUCKET"],
            "endpoint_url": os.environ.get("MEDIA_PRIVATE_S3_ENDPOINT") or os.environ.get("MEDIA_S3_ENDPOINT") or None,
            "region_name": os.environ.get("MEDIA_PRIVATE_S3_REGION") or os.environ.get("MEDIA_S3_REGION") or None,
            "access_key": os.environ.get("MEDIA_PRIVATE_S3_ACCESS_KEY") or os.environ.get("MEDIA_S3_ACCESS_KEY"),
            "secret_key": os.environ.get("MEDIA_PRIVATE_S3_SECRET_KEY") or os.environ.get("MEDIA_S3_SECRET_KEY"),
            "querystring_auth": True,      # signed links only…
            "querystring_expire": 120,     # …valid 2 minutes, handed out after the permission check
            "file_overwrite": False,
            "addressing_style": "path",
        },
    }

# Photos uploaded from the admin (services, staff): on Vercel the disk is
# read-only, so they go to S3-compatible storage (Supabase Storage,
# Cloudflare R2, AWS S3…). Without these variables, photo uploads will fail online.
if os.environ.get("MEDIA_S3_BUCKET"):
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": os.environ["MEDIA_S3_BUCKET"],
            "endpoint_url": os.environ.get("MEDIA_S3_ENDPOINT") or None,
            "region_name": os.environ.get("MEDIA_S3_REGION") or None,
            "access_key": os.environ.get("MEDIA_S3_ACCESS_KEY"),
            "secret_key": os.environ.get("MEDIA_S3_SECRET_KEY"),
            # public URL of the files, without "https://"
            # e.g. Supabase: <project>.supabase.co/storage/v1/object/public/<bucket>
            "custom_domain": os.environ.get("MEDIA_PUBLIC_URL", "").removeprefix("https://").rstrip("/") or None,
            "querystring_auth": False,     # public bucket: plain links, no expiring signature
            "file_overwrite": False,       # two photos with the same name do not overwrite each other
            "addressing_style": "path",
        },
    }

# Server errors (500) are written to the server log
LOGGING = {"version": 1, "disable_existing_loggers": False,
           "handlers": {"console": {"class": "logging.StreamHandler"}},
           "root": {"handlers": ["console"], "level": "WARNING"}}

# Behind Vercel's proxy, the visitor's IP is the first X-Forwarded-For entry (audit log).
AUDIT_TRUST_X_FORWARDED_FOR = True
