from django.contrib import admin

from .models import VisaApplication, VisaDocument


class VisaDocumentInline(admin.TabularInline):
    model = VisaDocument
    extra = 0
    fields = ("label", "uploaded_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(VisaApplication)
class VisaApplicationAdmin(admin.ModelAdmin):
    """Read-only: applications are processed in the console (/console/visas/)."""

    list_display = ("reference", "rule", "last_name", "first_name", "status", "fee_xaf", "created_at")
    list_filter = ("status",)
    search_fields = ("reference", "last_name", "customer__email")
    list_select_related = ("rule__country",)
    inlines = [VisaDocumentInline]
    exclude = ("visa_file",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
