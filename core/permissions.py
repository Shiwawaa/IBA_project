"""Who may open which page. Every view declares one of: @public, @customer_required, @staff_required.

A test (core.tests.DefaultDenyTests) fails if a view in the project declares nothing.
Roles are Django groups created by a data migration (core 0002); superusers have every role.
"""
from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

AGENT = "Agent"
ACCOUNTING = "Comptabilité"
ADMINISTRATOR = "Administrateur"
STAFF_GROUPS = (AGENT, ACCOUNTING, ADMINISTRATOR)

PUBLIC, CUSTOMER, STAFF = "public", "customer", "staff"


def staff_roles(user):
    """The staff groups of `user` (all of them for a superuser, none for a customer)."""
    if not user.is_authenticated or not user.is_active:
        return set()
    if user.is_superuser:
        return set(STAFF_GROUPS)
    cached = getattr(user, "_iba_staff_roles", None)
    if cached is None:
        cached = set(user.groups.filter(name__in=STAFF_GROUPS).values_list("name", flat=True))
        user._iba_staff_roles = cached
    return cached


def is_staff_member(user):
    return bool(staff_roles(user))


def _mark(view, access, roles=()):
    view.iba_access = access
    view.iba_roles = tuple(roles)
    return view


def public(view):
    """Anyone, logged in or not."""
    return _mark(view, PUBLIC)


def customer_required(view):
    """A logged-in user with a confirmed e-mail. Staff may also open these pages (their own data only)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse(settings.CUSTOMER_LOGIN_URL))
        if not user.is_active:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return _mark(wrapper, CUSTOMER)


def staff_required(*roles):
    """A staff member; with `roles`, one of those groups. Customers get 403, visitors the console login."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse(settings.LOGIN_URL))
            mine = staff_roles(user)
            if not mine or (roles and not mine & set(roles)):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return _mark(wrapper, STAFF, roles)
    return decorator
