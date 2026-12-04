"""The one way to write to the audit log.

record() is called inside the same transaction as the change it describes, so a rolled-back
change leaves no audit entry, and a committed one always has one.
Never pass personal data (passport numbers, phone numbers, documents) in `changes`.
"""
from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import AuditLog

SYSTEM = "système"
CUSTOMER = "client"


def client_ip(request):
    if request is None:
        return None
    if getattr(settings, "AUDIT_TRUST_X_FORWARDED_FOR", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def record(action, obj=None, *, actor=None, actor_label=None, request=None, before=None, after=None):
    if actor is None and request is not None and getattr(request, "user", None) is not None \
            and request.user.is_authenticated:
        actor = request.user
    if actor_label is None:
        actor_label = actor.get_username() if actor is not None else SYSTEM
    changes = {}
    if before is not None:
        changes["before"] = before
    if after is not None:
        changes["after"] = after
    return AuditLog.objects.create(
        actor=actor,
        actor_label=actor_label[:150],
        action=action,
        object_type=obj._meta.label if obj is not None else "",
        object_id=str(obj.pk) if obj is not None else "",
        object_repr=str(obj)[:200] if obj is not None else "",
        changes=changes,
        ip=client_ip(request),
    )


@receiver(user_logged_in)
def _logged_in(sender, request, user, **kwargs):
    record("auth.login", actor=user, request=request)


@receiver(user_logged_out)
def _logged_out(sender, request, user, **kwargs):
    if user is not None:
        record("auth.logout", actor=user, request=request)


@receiver(user_login_failed)
def _login_failed(sender, credentials, request=None, **kwargs):
    # Only the attempted username is kept (never the password: Django already strips it).
    username = str(credentials.get("username", ""))[:150]
    record("auth.login_failed", actor_label=username or "?", request=request)
