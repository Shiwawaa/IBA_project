from django.contrib import admin

from core.admin_mixins import AuditedAdminMixin

from .models import Payment, PaymentMethod


@admin.register(PaymentMethod)
class PaymentMethodAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("label_fr", "kind", "is_active", "requires_proof", "order")
    list_editable = ("order",)
    fieldsets = (
        (None, {"fields": ("kind", "label_fr", "label_en", "is_active", "order")}),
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
