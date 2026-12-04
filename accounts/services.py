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
