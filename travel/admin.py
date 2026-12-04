from django.contrib import admin
from django.utils import timezone

from core import audit
from core.admin_mixins import AuditedAdminMixin

from .models import Country, EntryRule, RequiredDocument


class EntryRuleInline(admin.StackedInline):
    model = EntryRule
    extra = 0
    show_change_link = True   # documents required are edited on the rule's own page
    fields = ("nationality", "regime", "max_stay_days", "official_url", "iba_fee_xaf", "processing_days",
              "notes_fr", "notes_en")


@admin.register(Country)
class CountryAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name_fr", "code", "published", "verified_on", "verified_by", "yellow_fever_required")
    list_filter = ("published", "yellow_fever_required")
    search_fields = ("name_fr", "name_en", "code")
    readonly_fields = ("verified_on", "verified_by")
    inlines = [EntryRuleInline]
    actions = ["mark_verified", "unpublish"]
    fieldsets = (
        (None, {"fields": ("code", "name_fr", "name_en", "currency")}),
        ("Santé", {"fields": ("yellow_fever_required", "health_fr", "health_en")}),
        ("Passeport et conseils", {"fields": ("passport_validity_months", "advice_fr", "advice_en")}),
        ("Vérification", {"fields": ("published", "verified_on", "verified_by"),
                          "description": "Publiez un pays seulement après avoir vérifié ses conditions d'entrée "
                                         "sur les sources officielles (ambassade, portail e-Visa)."}),
    )

    def save_model(self, request, obj, form, change):
        if "published" in form.changed_data and obj.published:
            obj.verified_on, obj.verified_by = timezone.localdate(), request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Vérifié aujourd'hui : publier")
    def mark_verified(self, request, queryset):
        for country in queryset:
            country.published, country.verified_on, country.verified_by = True, timezone.localdate(), request.user
            country.save(update_fields=["published", "verified_on", "verified_by"])
            audit.record("country.verified", country, request=request)

    @admin.action(description="Retirer de la publication")
    def unpublish(self, request, queryset):
        for country in queryset:
            country.published = False
            country.save(update_fields=["published"])
            audit.record("country.unpublished", country, request=request)


class RequiredDocumentInline(admin.TabularInline):
    model = RequiredDocument
    extra = 1
    fields = ("label_fr", "label_en", "mandatory", "order")


@admin.register(EntryRule)
class EntryRuleAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("country", "nationality", "regime", "iba_fee_xaf", "processing_days")
    list_filter = ("regime", "nationality")
    search_fields = ("country__name_fr", "country__code")
    autocomplete_fields = ("country",)
    inlines = [RequiredDocumentInline]
