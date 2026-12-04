"""Travel rules per destination country, and each passenger's travel notebook ("carnet de voyage").

Country data are loaded unpublished by `seed_countries`. IBA staff fill in the entry rules and mark a
country verified; only then is it shown to customers as reliable. Nothing here is guessed by the site.
"""
from django.conf import settings
from django.db import models

from core.storage import private_storage_for_fields, private_upload_to


class Country(models.Model):
    code = models.CharField("Code ISO", max_length=2, primary_key=True)
    name_fr = models.CharField("Nom (FR)", max_length=80)
    name_en = models.CharField("Nom (EN)", max_length=80)
    currency = models.CharField("Monnaie", max_length=80, blank=True, help_text="Ex. euro (EUR).")
    yellow_fever_required = models.BooleanField("Vaccin fièvre jaune exigé", default=False)
    health_fr = models.TextField("Santé / vaccins (FR)", blank=True)
    health_en = models.TextField("Santé / vaccins (EN)", blank=True)
    passport_validity_months = models.PositiveSmallIntegerField(
        "Validité minimale du passeport (mois après le retour)", default=6)
    advice_fr = models.TextField("Conseils pratiques (FR)", blank=True)
    advice_en = models.TextField("Conseils pratiques (EN)", blank=True)
    published = models.BooleanField(
        "Vérifié et publié", default=False,
        help_text="Cochez seulement après avoir vérifié les conditions sur les sources officielles.")
    verified_on = models.DateField("Vérifié le", null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", verbose_name="Vérifié par")

    class Meta:
        ordering = ["name_fr"]
        verbose_name = "pays"
        verbose_name_plural = "pays"

    def __str__(self):
        return f"{self.name_fr} ({self.code})"

    def name(self, language):
        return self.name_en if language == "en" else self.name_fr

    def health(self, language):
        return self.health_en if language == "en" and self.health_en else self.health_fr

    def advice(self, language):
        return self.advice_en if language == "en" and self.advice_en else self.advice_fr


class EntryRule(models.Model):
    """What a traveller of a given nationality needs to enter `country`."""

    class Regime(models.TextChoices):
        VISA_FREE = "VISA_FREE", "Sans visa"
        E_VISA = "E_VISA", "e-Visa (en ligne)"
        ON_ARRIVAL = "ON_ARRIVAL", "Visa à l'arrivée"
        EMBASSY = "EMBASSY", "Visa à l'ambassade / au consulat"

    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="entry_rules", verbose_name="Pays")
    nationality = models.CharField("Nationalité du passeport (code ISO)", max_length=2, default="CM")
    regime = models.CharField("Régime", max_length=12, choices=Regime.choices)
    max_stay_days = models.PositiveSmallIntegerField("Séjour maximum (jours)", null=True, blank=True)
    official_url = models.URLField("Site officiel", blank=True)
    iba_fee_xaf = models.PositiveBigIntegerField("Frais de service IBA (XAF)", null=True, blank=True,
                                                 help_text="Vide = IBA ne traite pas ce visa.")
    processing_days = models.PositiveSmallIntegerField("Délai habituel (jours)", null=True, blank=True)
    notes_fr = models.TextField("Procédure / remarques (FR)", blank=True)
    notes_en = models.TextField("Procédure / remarques (EN)", blank=True)

    class Meta:
        ordering = ["country", "nationality"]
        verbose_name = "condition d'entrée"
        verbose_name_plural = "conditions d'entrée"
        constraints = [models.UniqueConstraint(fields=["country", "nationality"], name="one_rule_per_nationality")]

    def __str__(self):
        return f"{self.country.name_fr} — passeport {self.nationality} : {self.get_regime_display()}"

    @property
    def needs_visa_document(self):
        return self.regime in (self.Regime.E_VISA, self.Regime.EMBASSY)

    def notes(self, language):
        return self.notes_en if language == "en" and self.notes_en else self.notes_fr


class RequiredDocument(models.Model):
    rule = models.ForeignKey(EntryRule, on_delete=models.CASCADE, related_name="documents",
                             verbose_name="Condition d'entrée")
    label_fr = models.CharField("Document (FR)", max_length=200)
    label_en = models.CharField("Document (EN)", max_length=200)
    mandatory = models.BooleanField("Obligatoire", default=True)
    order = models.PositiveSmallIntegerField("Ordre", default=0)

    class Meta:
        ordering = ["order", "pk"]
        verbose_name = "document exigé"
        verbose_name_plural = "documents exigés"

    def __str__(self):
        return self.label_fr

    def label(self, language):
        return self.label_en if language == "en" else self.label_fr


class TravelDocuments(models.Model):
    """What a passenger told IBA about their documents for one booking. Scans are optional and private."""

    passenger = models.OneToOneField("booking.Passenger", on_delete=models.CASCADE, related_name="travel_documents",
                                     verbose_name="Passager")
    nationality = models.CharField("Nationalité du passeport (code ISO)", max_length=2, default="CM")
    passport_expires_on = models.DateField("Passeport valable jusqu'au", null=True, blank=True)
    visa_valid_from = models.DateField("Visa valable du", null=True, blank=True)
    visa_valid_until = models.DateField("Visa valable jusqu'au", null=True, blank=True)
    yellow_fever_vaccinated = models.BooleanField("Vacciné contre la fièvre jaune", default=False)
    passport_scan = models.FileField("Passeport (scan)", storage=private_storage_for_fields,
                                     upload_to=private_upload_to("passports"), blank=True)
    visa_scan = models.FileField("Visa (scan)", storage=private_storage_for_fields,
                                 upload_to=private_upload_to("visas"), blank=True)
    consent_version = models.CharField("Version du consentement accepté", max_length=20, blank=True)
    consent_at = models.DateTimeField("Consentement donné le", null=True, blank=True)
    advice_read_at = models.DateTimeField("Informations pratiques lues le", null=True, blank=True)
    scans_deleted_at = models.DateTimeField("Scans supprimés le", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "documents de voyage"
        verbose_name_plural = "documents de voyage"

    def __str__(self):
        return str(self.passenger)
