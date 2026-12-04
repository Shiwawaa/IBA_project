"""Payments of bookings (and, in phase 3, of company invoices).

Rules (see payments/services.py, the only place that changes a payment):
- amounts are integer XAF;
- a payment becomes CONFIRMED only on the server, by an IBA staff member who checked the money arrived
  (later also by a verified provider callback); nothing the customer's browser sends confirms anything;
- payments are never edited or deleted: a mistake is corrected by a new decision, always audited;
- receipt numbers are sequential without gaps, per year (RC-2026-000001).
"""
from django.conf import settings
from django.db import models

from core.storage import private_storage_for_fields, private_upload_to


class PaymentMethod(models.Model):
    """A way to pay IBA (Orange Money, MTN MoMo, transfer…). Numbers and instructions are edited by IBA."""

    class Kind(models.TextChoices):
        ORANGE_MONEY = "OM", "Orange Money"
        MTN_MOMO = "MOMO", "MTN Mobile Money"
        TRANSFER = "TRANSFER", "Virement bancaire"
        CHEQUE = "CHEQUE", "Chèque"
        CASH = "CASH", "Espèces à l'agence"

    kind = models.CharField("Type", max_length=10, choices=Kind.choices)
    label_fr = models.CharField("Nom affiché (FR)", max_length=80)
    label_en = models.CharField("Nom affiché (EN)", max_length=80)
    account_details = models.TextField(
        "Coordonnées de paiement", blank=True,
        help_text="Numéro marchand, numéro de téléphone, RIB / IBAN, ordre du chèque… affichés au client.")
    instructions_fr = models.TextField("Instructions (FR)", blank=True)
    instructions_en = models.TextField("Instructions (EN)", blank=True)
    requires_proof = models.BooleanField(
        "Preuve obligatoire", default=True,
        help_text="Le client doit joindre une capture ou un reçu (PDF, JPG, PNG ; 4 Mo maximum).")
    is_active = models.BooleanField(
        "Proposé aux clients", default=False,
        help_text="Activez-le seulement quand les coordonnées de paiement sont renseignées.")
    order = models.PositiveSmallIntegerField("Ordre d'affichage", default=0)

    class Meta:
        ordering = ["order", "pk"]
        verbose_name = "moyen de paiement"
        verbose_name_plural = "moyens de paiement"

    def __str__(self):
        return self.label_fr

    def label(self, language):
        return self.label_en if language == "en" and self.label_en else self.label_fr

    def instructions(self, language):
        return self.instructions_en if language == "en" and self.instructions_en else self.instructions_fr


class Payment(models.Model):
    class Status(models.TextChoices):
        DECLARED = "DECLARED", "Déclaré, à vérifier"
        CONFIRMED = "CONFIRMED", "Confirmé"
        REJECTED = "REJECTED", "Refusé"

    # What is paid: a booking, a company invoice (credit) or a visa application fee. Exactly one.
    booking = models.ForeignKey("booking.Booking", on_delete=models.PROTECT, related_name="payments",
                                null=True, blank=True, verbose_name="Réservation")
    invoice = models.ForeignKey("billing.Invoice", on_delete=models.PROTECT, related_name="payments",
                                null=True, blank=True, verbose_name="Facture")
    visa_application = models.ForeignKey("visas.VisaApplication", on_delete=models.PROTECT, related_name="payments",
                                         null=True, blank=True, verbose_name="Demande de visa")
    method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, related_name="payments",
                               verbose_name="Moyen de paiement")
    amount_xaf = models.PositiveBigIntegerField("Montant (XAF)")
    payer_reference = models.CharField(
        "Référence de la transaction", max_length=80, blank=True,
        help_text="Identifiant de transaction OM/MoMo, référence du virement ou numéro du chèque.")
    proof = models.FileField("Preuve", storage=private_storage_for_fields,
                             upload_to=private_upload_to("payment-proofs"), blank=True)
    status = models.CharField("Statut", max_length=10, choices=Status.choices, default=Status.DECLARED,
                              db_index=True)
    declared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", verbose_name="Déclaré par (compte)")
    declared_at = models.DateTimeField("Déclaré le", auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+", verbose_name="Vérifié par")
    decided_at = models.DateTimeField("Vérifié le", null=True, blank=True)
    decision_note = models.TextField("Motif / remarque", blank=True)
    receipt_number = models.CharField("N° de reçu", max_length=20, unique=True, null=True, blank=True)

    class Meta:
        ordering = ["-declared_at"]
        verbose_name = "paiement"
        verbose_name_plural = "paiements"
        constraints = [
            # A booking has at most one payment waiting for verification.
            models.UniqueConstraint(fields=["booking"], condition=models.Q(status="DECLARED"),
                                    name="one_declared_payment_per_booking"),
            models.UniqueConstraint(fields=["invoice"], condition=models.Q(status="DECLARED"),
                                    name="one_declared_payment_per_invoice"),
            models.UniqueConstraint(fields=["visa_application"], condition=models.Q(status="DECLARED"),
                                    name="one_declared_payment_per_visa"),
            models.CheckConstraint(
                condition=(models.Q(booking__isnull=False, invoice__isnull=True, visa_application__isnull=True)
                           | models.Q(booking__isnull=True, invoice__isnull=False, visa_application__isnull=True)
                           | models.Q(booking__isnull=True, invoice__isnull=True, visa_application__isnull=False)),
                name="payment_for_exactly_one_subject"),
        ]

    def __str__(self):
        return self.receipt_number or f"Paiement {self.pk}"

    @property
    def subject(self):
        """What was paid, for display: booking PNR, invoice number or visa application reference."""
        if self.booking_id:
            return self.booking.pnr
        return self.invoice.number if self.invoice_id else self.visa_application.reference


class ReceiptCounter(models.Model):
    """Last receipt number of a year. Locked (select_for_update) while a number is allocated: no gaps."""

    year = models.PositiveSmallIntegerField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "compteur de reçus"
        verbose_name_plural = "compteurs de reçus"
