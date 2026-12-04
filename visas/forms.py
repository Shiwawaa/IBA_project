from django import forms
from django.utils.translation import gettext_lazy as _

from core.storage import validate_upload
from payments.forms import DeclarePaymentForm


class ApplicationForm(forms.Form):
    first_name = forms.CharField(label=_("Prénom du voyageur (comme sur le passeport)"), max_length=60)
    last_name = forms.CharField(label=_("Nom du voyageur (comme sur le passeport)"), max_length=60)
    travel_from = forms.DateField(label=_("Arrivée prévue"), widget=forms.DateInput(attrs={"type": "date"}))
    travel_to = forms.DateField(label=_("Départ prévu"), widget=forms.DateInput(attrs={"type": "date"}))
    booking = forms.ChoiceField(label=_("Réservation IBA liée (facultatif)"), required=False)

    def __init__(self, *args, bookings=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["booking"].choices = [("", "—")] + [(b.pk, f"{b.pnr} · {b.outbound}") for b in bookings]


class DocumentForm(forms.Form):
    file = forms.FileField(label=_("Fichier (PDF, JPG ou PNG, 4 Mo maximum)"))

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        validate_upload(uploaded)
        return uploaded


class PayVisaForm(DeclarePaymentForm):
    accept = forms.BooleanField(label=_("J'ai compris : le paiement ne garantit pas l'obtention du visa. La décision appartient exclusivement aux autorités du pays d'accueil. Les frais versés à IBA ne sont pas remboursables."))
