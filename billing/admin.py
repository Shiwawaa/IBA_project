from django.contrib import admin

from .models import Invoice, InvoiceLine


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0
    fields = ("booking", "description", "amount_xaf")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    """Read-only: invoices are generated (generate_invoices) and paid through the console, never edited."""

    list_display = ("number", "company", "period_start", "period_end", "total_xaf", "status", "due_on", "sent_at")
    list_filter = ("status", "company")
    search_fields = ("number", "company__name")
    list_select_related = ("company",)
    date_hierarchy = "issued_on"
    inlines = [InvoiceLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
