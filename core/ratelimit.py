"""Simple rate limit stored in the database (Vercel instances share no memory).

    if not ratelimit.allow(request, "signup"):
        ... show "too many attempts, try again later"
"""
from datetime import timedelta

from django.utils import timezone

from .audit import client_ip
from .models import RateLimitHit


def allow(request, scope, limit=5, window=timedelta(hours=1)):
    """Record one attempt for (scope, visitor IP); False once `limit` attempts happened within `window`."""
    now = timezone.now()
    key = f"{scope}:{client_ip(request) or '?'}"[:120]
    RateLimitHit.objects.filter(created_at__lt=now - window).delete()   # keeps the table small
    if RateLimitHit.objects.filter(key=key, created_at__gte=now - window).count() >= limit:
        return False
    RateLimitHit.objects.create(key=key)
    return True
