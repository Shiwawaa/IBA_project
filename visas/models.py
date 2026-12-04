"""Visa applications handled by IBA for its customers.

Paying the IBA fee never guarantees the visa: the host country decides, and the fee is non-refundable.
The customer accepts this (versioned text, date) before paying. Only visas/services.py changes a status.
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext

from core.storage import private_storage_for_fields, private_upload_to


class VisaApplication(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Brouillon (le client complète)"
        PAYMENT = "PAYMENT", "Paiement en cours de vérification"
        SUBMITTED = "SUBMITTED", "Reçue, en traitement par IBA"
        DOCS_REQUESTED = "DOCS_REQUESTED", "Documents demandés au client"
        FILED = "FILED", "Déposée auprès du pays"
        GRANTED = "GRANTED", "Visa accordé"
        REFUSED = "REFUSED", "Visa refusé"

    reference = models.CharField("Référence", max_length=12, unique=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="visa_applications",
                                 verbose_name="Compte client")
    rule = models.ForeignKey("travel.EntryRule", on_delete=models.PROTECT, related_name="applications",
                             verbose_name="Condition d'entrée")
    booking = models.ForeignKey("booking.Booking", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="visa_applications", verbose_name="Réservation liée")
    first_name = models.CharField("Prénom du voyageur", max_length=60)
    last_name = models.CharField("Nom du voyageur", max_length=60)
    travel_from = models.DateField("Arrivée prévue")
    travel_to = models.DateField("Départ prévu")
    fee_xaf = models.PositiveBigIntegerField("Frais IBA (XAF)")
    status = models.CharField("Statut", max_length=16, choices=Status.choices, default=Status.DRAFT, db_index=True)
    consent_version = models.CharField("Version des conditions acceptées", max_length=20, blank=True)
    consent_at = models.DateTimeField("Conditions acceptées le", null=True, blank=True)
    customer_message = models.TextField("Message au client", blank=True,
                                        help_text="Visible par le client (documents à renvoyer, motif du refus…).")
    staff_note = models.TextField("Note interne IBA", blank=True)
    visa_file = models.FileField("Visa obtenu", storage=private_storage_for_fields,
                                 upload_to=private_upload_to("visas-granted"), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "demande de visa"
        verbose_name_plural = "demandes de visa"

    def __str__(self):
        return self.reference

    @property
    def country(self):
        return self.rule.country

    @property
    def status_label(self):
        return {
            self.Status.DRAFT: gettext("À compléter"),
            self.Status.PAYMENT: gettext("Paiement en cours de vérification"),
            self.Status.SUBMITTED: gettext("Reçue, en traitement par IBA"),
            self.Status.DOCS_REQUESTED: gettext("Documents demandés"),
            self.Status.FILED: gettext("Déposée auprès du pays"),
            self.Status.GRANTED: gettext("Visa accordé"),
            self.Status.REFUSED: gettext("Visa refusé"),
        }.get(self.status, self.status)

    @property
    def editable_by_customer(self):
        return self.status in (self.Status.DRAFT, self.Status.DOCS_REQUESTED)


class VisaDocument(models.Model):
    application = models.ForeignKey(VisaApplication, on_delete=models.CASCADE, related_name="documents",
                                    verbose_name="Demande")
    required = models.ForeignKey("travel.RequiredDocument", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+", verbose_name="Document exigé")
    label = models.CharField("Document", max_length=200)
    file = models.FileField("Fichier", storage=private_storage_for_fields, upload_to=private_upload_to("visa-docs"))
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
        verbose_name = "document de demande de visa"
        verbose_name_plural = "documents de demande de visa"

    def __str__(self):
        return f"{self.application} — {self.label}"
