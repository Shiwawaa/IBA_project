"""Picks the settings: production unless DJANGO_ENV=dev (fail closed).

On Vercel (VERCEL=1) or with IBA_PRODUCTION=1, production is forced even if DJANGO_ENV=dev.
On your PC, put DJANGO_ENV=dev in the .env file (never committed, never deployed).
"""
import os
from pathlib import Path


def _load_dotenv(path):
    """Minimal .env reader: KEY=value lines; real environment variables win; empty values ignored."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value:
            os.environ.setdefault(key, value)


_load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

_forced_prod = os.environ.get("VERCEL") == "1" or os.environ.get("IBA_PRODUCTION") == "1"

if os.environ.get("DJANGO_ENV") == "dev" and not _forced_prod:
    from .dev import *  # noqa: F403
else:
    from .prod import *  # noqa: F403
