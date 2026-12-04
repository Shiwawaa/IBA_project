"""Invoices of corporate customers who book on credit.

- A credit booking is billed once: InvoiceLine.booking is unique.
- Invoice numbers are sequential without gaps, per year (FA-2026-00001), allocated from a locked counter.
- An issued invoice is never edited. Payments (payments.Payment with invoice=…) reduce what remains due.
"""
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class Invoice(models.Model):
    class Status(models.TextChoices):
        ISSUED = "ISSUED", "Émise"
        PARTIAL = "PARTIAL", "Partiellement payée"
        PAID = "PAID", "Payée"

    number = models.CharField("Numéro", max_length=20, unique=True)
    company = models.ForeignKey("accounts.Company", on_delete=models.PROTECT, related_name="invoices",
                                verbose_name="Entreprise")
    period_start = models.DateField("Début de période")
    period_end = models.DateField("Fin de période")
    issued_on = models.DateField("Date d'émission")
    due_on = models.DateField("Échéance")
    total_xaf = models.PositiveBigIntegerField("Total (XAF)")
    status = models.CharField("Statut", max_length=10, choices=Status.choices, default=Status.ISSUED, db_index=True)
    sent_at = models.DateTimeField("Envoyée par e-mail le", null=True, blank=True)
    last_reminder_on = models.DateField("Dernière relance", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_on", "-number"]
        verbose_name = "facture"
        verbose_name_plural = "factures"
        constraints = [
            models.UniqueConstraint(fields=["company", "period_start", "period_end"], name="one_invoice_per_period"),
        ]

    def __str__(self):
        return self.number

    @property
    def paid_xaf(self):
        return self.payments.filter(status="CONFIRMED").aggregate(s=Sum("amount_xaf"))["s"] or 0

    @property
    def remaining_xaf(self):
        return max(self.total_xaf - self.paid_xaf, 0)

    @property
    def is_overdue(self):
        return self.status != self.Status.PAID and self.due_on < timezone.localdate()


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines", verbose_name="Facture")
    booking = models.OneToOneField("booking.Booking", on_delete=models.PROTECT, related_name="invoice_line",
                                   verbose_name="Réservation")
    description = models.CharField("Désignation", max_length=255)
    amount_xaf = models.PositiveBigIntegerField("Montant (XAF)")

    class Meta:
        ordering = ["pk"]
        verbose_name = "ligne de facture"
        verbose_name_plural = "lignes de facture"

    def __str__(self):
        return f"{self.invoice} — {self.description}"


class InvoiceCounter(models.Model):
    year = models.PositiveSmallIntegerField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "compteur de factures"
        verbose_name_plural = "compteurs de factures"
