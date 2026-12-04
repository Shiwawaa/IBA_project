import unicodedata

from django import forms
from django.core.exceptions import ValidationError
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from core.storage import validate_upload

from .models import Country


def _sort_key(name):
    """Alphabetical order that ignores accents: Bénin before Burundi, Côte d'Ivoire before Cuba."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()


def nationality_choices():
    language = translation.get_language()
    names = [(c.code, c.name(language)) for c in Country.objects.all()]
    return sorted(names, key=lambda item: _sort_key(item[1]))


class TravelDocumentsForm(forms.Form):
    nationality = forms.ChoiceField(label=_("Nationalité du passeport"))
    passport_expires_on = forms.DateField(label=_("Date d'expiration du passeport"), required=False,
                                          widget=forms.DateInput(attrs={"type": "date"}))
    visa_valid_from = forms.DateField(label=_("Visa valable du"), required=False,
                                      widget=forms.DateInput(attrs={"type": "date"}))
    visa_valid_until = forms.DateField(label=_("Visa valable jusqu'au"), required=False,
                                       widget=forms.DateInput(attrs={"type": "date"}))
    yellow_fever_vaccinated = forms.BooleanField(label=_("Je suis vacciné(e) contre la fièvre jaune"), required=False)
    passport_scan = forms.FileField(label=_("Scan du passeport (facultatif)"), required=False)
    visa_scan = forms.FileField(label=_("Scan du visa (facultatif)"), required=False)
    consent = forms.BooleanField(required=False, label=_("J'accepte qu'IBA conserve ces documents pour préparer mon voyage. Ils sont supprimés automatiquement 30 jours après mon retour."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["nationality"].choices = nationality_choices()

    def clean_passport_scan(self):
        uploaded = self.cleaned_data.get("passport_scan")
        if uploaded:
            validate_upload(uploaded)
        return uploaded

    def clean_visa_scan(self):
        uploaded = self.cleaned_data.get("visa_scan")
        if uploaded:
            validate_upload(uploaded)
        return uploaded

    def clean(self):
        data = super().clean()
        start, end = data.get("visa_valid_from"), data.get("visa_valid_until")
        if start and end and end < start:
            self.add_error("visa_valid_until", _("La fin du visa est avant son début."))
        if (data.get("passport_scan") or data.get("visa_scan")) and not data.get("consent"):
            raise ValidationError(_("Pour envoyer un scan, cochez la case de consentement."))
        return data
