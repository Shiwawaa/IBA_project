"""Account rules shared by views, admin and later phases (payments, credit)."""
from .models import CompanyMember, CustomerProfile


def get_profile(user):
    """The user's profile, created empty on first use."""
    profile, _created = CustomerProfile.objects.get_or_create(user=user)
    return profile


def active_membership(user):
    """The user's active membership of an active company, or None (individual customer)."""
    if not user.is_authenticated:
        return None
    return (CompanyMember.objects.select_related("company")
            .filter(user=user, is_active=True, company__is_active=True).first())


def visible_bookings(user):
    """Bookings `user` may see in "Mon espace": their own; a company MANAGER also sees the company's.

    The single rule used by every customer page (list, detail, cancel). Staff use the console instead.
    """
    from django.db.models import Q

    from booking.models import Booking

    from .models import CompanyMember
    if not user.is_authenticated:
        return Booking.objects.none()
    rule = Q(customer=user)
    membership = active_membership(user)
    if membership and membership.role == CompanyMember.Role.MANAGER:
        rule |= Q(company=membership.company)
    return Booking.objects.filter(rule)
