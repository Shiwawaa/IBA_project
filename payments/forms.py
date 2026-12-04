from django import forms
from django.utils.translation import gettext_lazy as _

from core.storage import validate_upload

from .models import PaymentMethod


class DeclarePaymentForm(forms.Form):
    method = forms.ModelChoiceField(queryset=PaymentMethod.objects.filter(is_active=True), widget=forms.RadioSelect,
                                    empty_label=None, label=_("Moyen de paiement"))
    reference = forms.CharField(label=_("Référence de la transaction"), max_length=80, required=False)
    proof = forms.FileField(label=_("Preuve du paiement (PDF, JPG ou PNG, 4 Mo maximum)"), required=False)

    def clean_proof(self):
        uploaded = self.cleaned_data.get("proof")
        if uploaded:
            validate_upload(uploaded)
        return uploaded
