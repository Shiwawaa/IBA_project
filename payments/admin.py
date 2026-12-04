from django.contrib import admin

from core.admin_mixins import AuditedAdminMixin

from .models import Payment, PaymentMethod, ProviderEvent, ProviderTransaction


@admin.register(PaymentMethod)
class PaymentMethodAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("label_fr", "kind", "provider", "is_active", "requires_proof", "order")
    list_editable = ("order",)
    fieldsets = (
        (None, {"fields": ("kind", "label_fr", "label_en", "provider", "is_active", "order")}),
        ("Ce que voit le client", {"fields": ("account_details", "instructions_fr", "instructions_en",
                                               "requires_proof")}),
    )


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Read-only: payments are confirmed or refused in the console (/console/paiements/), never edited."""

    list_display = ("declared_at", "booking", "invoice", "visa_application", "method", "amount_xaf", "status",
                    "receipt_number",
                    "decided_by")
    list_filter = ("status", "method")
    search_fields = ("booking__pnr", "invoice__number", "payer_reference", "receipt_number")
    list_select_related = ("booking", "invoice", "method", "decided_by")
    date_hierarchy = "declared_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ProviderTransaction)
class ProviderTransactionAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "provider", "reference", "external_id", "status", "amount_xaf", "payment")
    list_filter = ("provider", "status")
    search_fields = ("reference", "external_id")
    list_select_related = ("payment",)


@admin.register(ProviderEvent)
class ProviderEventAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "provider", "kind", "accepted", "transaction")
    list_filter = ("provider", "kind", "accepted")
    list_select_related = ("transaction",)
