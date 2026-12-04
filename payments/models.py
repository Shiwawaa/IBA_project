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
    provider = models.CharField(
        "Prestataire", max_length=30, default="manual",
        help_text="« manual » : le client paie hors du site et IBA vérifie. Sinon, code d'un prestataire en ligne "
                  "configuré (voir docs/PAYMENT_PROVIDERS.md), ex. cinetpay, campay.")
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

    def clean(self):
        from django.core.exceptions import ValidationError

        from . import providers
        if self.provider not in providers.known_codes():
            choices = ", ".join(providers.known_codes())
            raise ValidationError({"provider": f"Prestataire inconnu. Choix possibles : {choices}."})
        if providers.is_online(self.provider) and self.provider not in providers.configured_codes():
            raise ValidationError({"provider": "Ce prestataire n'est pas configuré sur ce serveur (clés manquantes)."})

    @property
    def is_online(self):
        from . import providers
        return providers.is_online(self.provider)

    def label(self, language):
        return self.label_en if language == "en" and self.label_en else self.label_fr

    def instructions(self, language):
        return self.instructions_en if language == "en" and self.instructions_en else self.instructions_fr


class Payment(models.Model):
    class Status(models.TextChoices):
        DECLARED = "DECLARED", "Déclaré, à vérifier"
        PENDING = "PENDING", "En ligne, en attente du prestataire"
        CONFIRMED = "CONFIRMED", "Confirmé"
        REJECTED = "REJECTED", "Refusé"
        FAILED = "FAILED", "Échoué / abandonné (en ligne)"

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
    # Set when something needs a human (e.g. money received online for a booking that has expired meanwhile,
    # or an amount that does not match). Shown in the console; never resolved automatically.
    needs_review = models.BooleanField("À examiner par IBA", default=False, db_index=True)
    review_note = models.TextField("Pourquoi examiner", blank=True)

    class Meta:
        ordering = ["-declared_at"]
        verbose_name = "paiement"
        verbose_name_plural = "paiements"
        constraints = [
            # At most one payment in progress (declared, or online waiting for the provider) per subject.
            models.UniqueConstraint(fields=["booking"], condition=models.Q(status__in=["DECLARED", "PENDING"]),
                                    name="one_payment_in_progress_per_booking"),
            models.UniqueConstraint(fields=["invoice"], condition=models.Q(status__in=["DECLARED", "PENDING"]),
                                    name="one_payment_in_progress_per_invoice"),
            models.UniqueConstraint(fields=["visa_application"], condition=models.Q(status__in=["DECLARED", "PENDING"]),
                                    name="one_payment_in_progress_per_visa"),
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


IN_PROGRESS = (Payment.Status.DECLARED, Payment.Status.PENDING)


class ProviderTransaction(models.Model):
    """One online payment attempt at a provider (CinetPay, Campay, Orange Money API…).

    `reference` is OUR id, sent to the provider; `external_id` is theirs. A provider's transaction can
    only ever be linked to one attempt (unique), so a replayed notification cannot pay twice.
    """

    class Status(models.TextChoices):
        STARTED = "STARTED", "Démarrée"
        SUCCESS = "SUCCESS", "Réussie (confirmée par le prestataire)"
        FAILED = "FAILED", "Échouée"
        EXPIRED = "EXPIRED", "Expirée / abandonnée"

    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="provider_tx",
                                   verbose_name="Paiement")
    provider = models.CharField("Prestataire", max_length=30, db_index=True)
    reference = models.CharField("Notre référence", max_length=40, unique=True)
    external_id = models.CharField("Référence du prestataire", max_length=120, null=True, blank=True)
    status = models.CharField("Statut", max_length=10, choices=Status.choices, default=Status.STARTED, db_index=True)
    amount_xaf = models.PositiveBigIntegerField("Montant (XAF)")
    currency = models.CharField("Devise", max_length=3, default="XAF")
    checkout_url = models.URLField("Page de paiement", max_length=1000, blank=True)
    provider_status = models.CharField("Statut brut du prestataire", max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_checked_at = models.DateTimeField("Dernière vérification", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "transaction en ligne"
        verbose_name_plural = "transactions en ligne"
        constraints = [
            models.UniqueConstraint(fields=["provider", "external_id"], condition=models.Q(external_id__isnull=False),
                                    name="one_attempt_per_provider_transaction"),
        ]

    def __str__(self):
        return self.reference


class ProviderEvent(models.Model):
    """Append-only log of what each provider told us (start, notifications, status checks). No secrets."""

    class Kind(models.TextChoices):
        START = "START", "Démarrage"
        NOTIFICATION = "NOTIFICATION", "Notification reçue"
        STATUS_CHECK = "STATUS_CHECK", "Vérification du statut"

    transaction = models.ForeignKey(ProviderTransaction, on_delete=models.PROTECT, related_name="events",
                                    null=True, blank=True, verbose_name="Transaction")
    provider = models.CharField("Prestataire", max_length=30)
    kind = models.CharField("Type", max_length=14, choices=Kind.choices)
    accepted = models.BooleanField("Acceptée", default=True)
    detail = models.JSONField("Détail", default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "événement prestataire"
        verbose_name_plural = "événements prestataires"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("Le journal des prestataires est en ajout seul.")
        super().save(*args, **kwargs)


class ReceiptCounter(models.Model):
    """Last receipt number of a year. Locked (select_for_update) while a number is allocated: no gaps."""

    year = models.PositiveSmallIntegerField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "compteur de reçus"
        verbose_name_plural = "compteurs de reçus"
