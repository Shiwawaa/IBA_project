from django import forms
from django.core.validators import RegexValidator

OTHER = "Autre demande"


class ContactForm(forms.Form):
    name = forms.CharField(label="Nom complet", min_length=2, max_length=80,
                           error_messages={"required": "Indiquez votre nom.", "min_length": "Indiquez votre nom."})
    email = forms.EmailField(label="Adresse e-mail",
                             error_messages={"required": "Indiquez votre adresse e-mail.", "invalid": "Adresse e-mail invalide."})
    phone = forms.CharField(
        label="Téléphone (facultatif)", required=False, max_length=20,
        validators=[RegexValidator(r"^\+?[0-9 ]{8,20}$", "Numéro invalide (8 à 20 chiffres, « + » autorisé).")])
    subject = forms.ChoiceField(label="Sujet", error_messages={"invalid_choice": "Choisissez un sujet dans la liste."})
    message = forms.CharField(
        label="Votre message", min_length=10, max_length=2000, widget=forms.Textarea,
        error_messages={"required": "Écrivez votre message.", "min_length": "Votre message est trop court (10 caractères minimum)."})

    def __init__(self, *args, subjects=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].choices = [(s, s) for s in [*subjects, OTHER]]