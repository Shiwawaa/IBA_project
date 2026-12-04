from django import forms
from django.utils.translation import gettext_lazy as _

from core.storage import validate_upload

from .models import PaymentMethod


class DeclarePaymentForm(forms.Form):
    # Cash is paid at the agency and recorded there by staff: never declared online (it would hold seats).
    method = forms.ModelChoiceField(
        queryset=PaymentMethod.objects.filter(is_active=True).exclude(kind=PaymentMethod.Kind.CASH),
        widget=forms.RadioSelect, empty_label=None, label=_("Moyen de paiement"))
    reference = forms.CharField(label=_("Référence de la transaction"), max_length=80, required=False)
    proof = forms.FileField(label=_("Preuve du paiement (PDF, JPG ou PNG, 4 Mo maximum)"), required=False)

    def clean_proof(self):
        uploaded = self.cleaned_data.get("proof")
        if uploaded:
            validate_upload(uploaded)
        return uploaded


class ConfirmForm(forms.Form):
    note = forms.CharField(label="Remarque (facultatif)", max_length=500, required=False,
                           widget=forms.Textarea(attrs={"rows": 2}))


class RejectForm(forms.Form):
    reason = forms.CharField(label="Motif du refus (communiqué au client)", max_length=500,
                             widget=forms.Textarea(attrs={"rows": 3}))


class CounterPaymentForm(forms.Form):
    method = forms.ModelChoiceField(queryset=PaymentMethod.objects.all(), label="Moyen de paiement", empty_label=None)
    reference = forms.CharField(label="Référence (n° de chèque, de transaction…)", max_length=80, required=False)
    note = forms.CharField(label="Remarque (facultatif)", max_length=500, required=False)


class DeclareInvoicePaymentForm(DeclarePaymentForm):
    amount_xaf = forms.IntegerField(label=_("Montant payé (XAF)"), min_value=1)


class CounterInvoicePaymentForm(CounterPaymentForm):
    amount_xaf = forms.IntegerField(label="Montant reçu (XAF)", min_value=1)
