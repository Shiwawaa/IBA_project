from django.contrib import admin, messages

from . import services
from .models import Airport, Booking, Flight, Passenger


@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ("code", "city", "name", "country", "priority", "is_active")
    search_fields = ("code", "city", "name")
    list_filter = ("country", "is_active", "priority")
    list_editable = ("priority", "is_active")


@admin.register(Flight)
class FlightAdmin(admin.ModelAdmin):
    list_display = ("number", "origin", "destination", "departure", "price_xaf",
                    "seats_available", "seats_total", "is_active")
    list_filter = ("origin", "destination", "is_active")
    date_hierarchy = "departure"
    search_fields = ("number",)
    autocomplete_fields = ("origin", "destination")


class PassengerInline(admin.TabularInline):
    """Names can be corrected; the passenger count is tied to the held seats."""
    model = Passenger
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("pnr", "status", "outbound", "inbound", "passengers_count", "total_xaf",
                    "contact_phone", "expires_at")
    list_filter = ("status", "payment_mode", "company")
    list_select_related = ("outbound", "inbound", "customer", "company")
    search_fields = ("pnr", "contact_email", "contact_phone", "passengers__last_name")
    # Status, flights, count and price change only through services.py (seat inventory).
    readonly_fields = ("pnr", "status", "outbound", "inbound", "passengers_count", "total_xaf",
                       "customer", "company", "payment_mode", "created_at", "paid_at")
    inlines = [PassengerInline]
    actions = ["mark_paid", "cancel"]

    # Adding by hand would hold no seats; deleting would release none. Cancel instead.
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Marquer comme payée (confirmer)")
    def mark_paid(self, request, queryset):
        for b in queryset:
            try:
                services.mark_paid(b, request=request)
            except services.BookingError as e:
                self.message_user(request, f"{b.pnr} : {e}", messages.WARNING)

    @admin.action(description="Annuler et libérer les places")
    def cancel(self, request, queryset):
        for b in queryset:
            try:
                services.cancel_booking(b, request=request)
            except services.BookingError as e:
                self.message_user(request, f"{b.pnr} : {e}", messages.WARNING)
