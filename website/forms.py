from django import forms
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _

OTHER = "Autre demande"


class ContactForm(forms.Form):
    name = forms.CharField(label=_("Nom complet"), min_length=2, max_length=80,
                           error_messages={"required": _("Indiquez votre nom."),
                                           "min_length": _("Indiquez votre nom.")})
    email = forms.EmailField(label=_("Adresse e-mail"),
                             error_messages={"required": _("Indiquez votre adresse e-mail."),
                                             "invalid": _("Adresse e-mail invalide.")})
    phone = forms.CharField(
        label=_("Téléphone (facultatif)"), required=False, max_length=20,
        validators=[RegexValidator(r"^\+?[0-9 ]{8,20}$",
                                   _("Numéro invalide (8 à 20 chiffres, « + » autorisé)."))])
    subject = forms.ChoiceField(label=_("Sujet"),
                                error_messages={"invalid_choice": _("Choisissez un sujet dans la liste.")})
    message = forms.CharField(
        label=_("Votre message"), min_length=10, max_length=2000, widget=forms.Textarea,
        error_messages={"required": _("Écrivez votre message."),
                        "min_length": _("Votre message est trop court (10 caractères minimum).")})

    def __init__(self, *args, subjects=(), **kwargs):
        super().__init__(*args, **kwargs)
        choices = []
        for item in subjects:
            if isinstance(item, (tuple, list)):
                choices.append(tuple(item))
            else:
                choices.append((item, item))
        choices.append((OTHER, _("Autre demande")))
        self.fields["subject"].choices = choices
