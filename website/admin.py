from django.contrib import admin
from django.utils.html import format_html

from .models import ContactMessage, Service, StaffMember


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("title", "icon", "tone", "order", "is_active")
    list_editable = ("order", "is_active")


@admin.register(StaffMember)
class StaffMemberAdmin(admin.ModelAdmin):
    list_display = ("photo_preview", "name", "role", "order", "is_active")
    list_display_links = ("photo_preview", "name")
    list_editable = ("order", "is_active")

    @admin.display(description="Photo")
    def photo_preview(self, obj):
        if obj.photo:
            return format_html('<img src="{}" style="width:44px;height:44px;object-fit:cover;border-radius:50%">',
                               obj.photo.url)
        return "—"


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "name", "subject", "email", "phone", "email_sent")
    list_filter = ("email_sent", "subject")
    search_fields = ("name", "email", "message")
    readonly_fields = [f.name for f in ContactMessage._meta.fields]

    def has_add_permission(self, request):
        return False
