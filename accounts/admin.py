from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from core import audit
from core.admin_mixins import AuditedAdminMixin

from . import emails
from .forms_admin import UserChangeAdminForm, UserCreationAdminForm
from .models import Company, CompanyMember, CustomerProfile, User


def _invite(modeladmin, request, pairs):
    """pairs: (user, company or None). Sends the "choose your password" e-mail to active users."""
    sent = 0
    for user, company in pairs:
        if not user.is_active:
            modeladmin.message_user(request, f"{user.email} : compte désactivé, invitation non envoyée.",
                                    messages.WARNING)
            continue
        emails.send_invitation(request, user, company)
        audit.record("user.invited", user, request=request,
                     after={"company": company.name if company else None})
        sent += 1
    if sent:
        modeladmin.message_user(request, f"{sent} invitation(s) envoyée(s) (lien valable 3 jours).")


class CustomerProfileInline(admin.StackedInline):
    model = CustomerProfile
    can_delete = False
    extra = 0


@admin.register(User)
class UserAdmin(AuditedAdminMixin, BaseUserAdmin):
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm
    inlines = [CustomerProfileInline]
    actions = ["send_invitation"]
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "is_staff", "is_active", "email_verified_at")
    list_filter = ("is_staff", "is_superuser", "is_active", "groups")
    search_fields = ("email", "first_name", "last_name")
    readonly_fields = ("last_login", "date_joined", "email_verified_at")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Identité", {"fields": ("first_name", "last_name")}),
        ("Accès", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("email_verified_at", "last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "usable_password", "password1", "password2")}),
    )

    @admin.action(description="Envoyer une invitation (le client choisit son mot de passe)")
    def send_invitation(self, request, queryset):
        from .services import active_membership
        _invite(self, request, [(u, getattr(active_membership(u), "company", None)) for u in queryset])


class CompanyMemberInline(admin.TabularInline):
    model = CompanyMember
    extra = 0
    autocomplete_fields = ("user",)
    fields = ("user", "role", "is_active", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Company)
class CompanyAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "billing_email", "credit_limit_xaf", "billing_cycle", "payment_terms_days", "is_active")
    list_filter = ("is_active", "billing_cycle")
    search_fields = ("name", "tax_number", "billing_email")
    inlines = [CompanyMemberInline]
    fieldsets = (
        (None, {"fields": ("name", "tax_number", "is_active")}),
        ("Contact", {"fields": ("billing_email", "phone", "address")}),
        ("Crédit et facturation", {"fields": ("credit_limit_xaf", "billing_cycle", "payment_terms_days")}),
    )


@admin.register(CompanyMember)
class CompanyMemberAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("user", "company", "role", "is_active", "created_at")
    list_filter = ("role", "is_active", "company")
    search_fields = ("user__email", "company__name")
    autocomplete_fields = ("user", "company")
    list_select_related = ("user", "company")
    actions = ["send_invitation"]

    @admin.action(description="Envoyer une invitation (le client choisit son mot de passe)")
    def send_invitation(self, request, queryset):
        _invite(self, request, [(m.user, m.company) for m in queryset.select_related("user", "company")])
