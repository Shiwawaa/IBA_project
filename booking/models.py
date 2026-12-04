from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext

from core.storage import private_storage_for_fields, private_upload_to

from .text import norm


class Airport(models.Model):
    code = models.CharField("Code IATA", max_length=3, primary_key=True)
    city = models.CharField("Ville", max_length=80)
    name = models.CharField("Aéroport", max_length=120)
    country = models.CharField("Pays", max_length=60)
    country_code = models.CharField("Code pays (ISO)", max_length=2, blank=True, db_index=True,
                                    help_text="Ex. FR, CM. Rempli par seed_airports ; sert au carnet de voyage.")
    is_active = models.BooleanField("Actif", default=True)
    priority = models.PositiveSmallIntegerField(
        "Priorité", default=0,
        help_text="Les aéroports prioritaires sont proposés en premier dans les suggestions.")
    search_text = models.TextField(editable=False, default="")

    class Meta:
        ordering = ["city"]
        verbose_name = "aéroport"
        verbose_name_plural = "aéroports"

    def __str__(self):
        return f"{self.city} ({self.code})"

    @staticmethod
    def make_search_text(code, city, name, country):
        return " ".join(norm(x) for x in (code, city, name, country))

    def save(self, *args, **kwargs):
        self.search_text = self.make_search_text(self.code, self.city, self.name, self.country)
        if kwargs.get("update_fields") is not None:   # update_or_create() only saves the modified fields
            kwargs["update_fields"] = {*kwargs["update_fields"], "search_text"}
        super().save(*args, **kwargs)


class Flight(models.Model):
    number = models.CharField("N° de vol", max_length=8)
    origin = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name="departures", verbose_name="Départ")
    destination = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name="arrivals", verbose_name="Arrivée")
    departure = models.DateTimeField("Départ (date et heure)")
    arrival = models.DateTimeField("Arrivée (date et heure)")
    price_xaf = models.PositiveIntegerField("Tarif adulte (XAF)")
    seats_total = models.PositiveSmallIntegerField("Places au total")
    seats_available = models.PositiveSmallIntegerField(
        "Places disponibles", null=True, blank=True,
        help_text="Laissez vide à la création : égal au nombre total de places.",
    )
    is_active = models.BooleanField("Ouvert à la vente", default=True)

    class Meta:
        ordering = ["departure"]
        verbose_name = "vol"
        verbose_name_plural = "vols"
        indexes = [models.Index(fields=["origin", "destination", "departure"])]

    def __str__(self):
        return f"{self.number} {self.origin_id}→{self.destination_id} {self.departure:%d/%m/%Y %H:%M}"

    def clean(self):
        if self.origin_id and self.origin_id == self.destination_id:
            raise ValidationError("Le départ et l'arrivée doivent être différents.")
        if self.departure and self.arrival and self.arrival <= self.departure:
            raise ValidationError("L'arrivée doit être après le départ.")
        if self.seats_available is not None and self.seats_available > self.seats_total:
            raise ValidationError("Les places disponibles dépassent le total.")

    def save(self, *args, **kwargs):
        if self._state.adding and self.seats_available is None:
            self.seats_available = self.seats_total
        super().save(*args, **kwargs)


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "En attente de paiement"
        CONFIRMED = "CONFIRMED", "Confirmée"
        CANCELLED = "CANCELLED", "Annulée"
        EXPIRED = "EXPIRED", "Expirée"

    pnr = models.CharField("Numéro de réservation", max_length=10, unique=True, editable=False)
    status = models.CharField("Statut", max_length=10, choices=Status.choices, default=Status.PENDING)
    outbound = models.ForeignKey(Flight, on_delete=models.PROTECT, related_name="outbound_bookings",
                                 verbose_name="Vol aller")
    inbound = models.ForeignKey(Flight, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="inbound_bookings", verbose_name="Vol retour")
    passengers_count = models.PositiveSmallIntegerField("Passagers")
    total_xaf = models.PositiveIntegerField("Total (XAF)")
    contact_email = models.EmailField("E-mail")
    contact_phone = models.CharField("Téléphone", max_length=30)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField("Paiement avant le")
    paid_at = models.DateTimeField("Payée le", null=True, blank=True)

    class PaymentMode(models.TextChoices):
        PREPAID = "PREPAID", "Paiement immédiat"
        CREDIT = "CREDIT", "À crédit (facture entreprise)"

    # Who booked: empty for a booking made without an account (still allowed).
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="bookings", verbose_name="Compte client")
    company = models.ForeignKey("accounts.Company", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="bookings", verbose_name="Entreprise")
    payment_mode = models.CharField("Mode de paiement", max_length=10, choices=PaymentMode.choices,
                                    default=PaymentMode.PREPAID)

    # E-ticket issued by an IBA agent after payment (private file, served only to who may open the booking).
    ticket_file = models.FileField("Billet électronique", storage=private_storage_for_fields,
                                   upload_to=private_upload_to("tickets"), blank=True)
    ticket_issued_at = models.DateTimeField("Billet émis le", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "réservation"
        verbose_name_plural = "réservations"

    def __str__(self):
        return self.pnr

    @property
    def status_label(self):
        return {
            self.Status.PENDING: gettext("En attente de paiement"),
            self.Status.CONFIRMED: gettext("Confirmée"),
            self.Status.CANCELLED: gettext("Annulée"),
            self.Status.EXPIRED: gettext("Expirée"),
        }.get(self.status, self.status)


class Passenger(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="passengers")
    first_name = models.CharField("Prénom", max_length=60)
    last_name = models.CharField("Nom", max_length=60)

    class Meta:
        verbose_name = "passager"
        verbose_name_plural = "passagers"

    def __str__(self):
        return f"{self.first_name} {self.last_name}"
