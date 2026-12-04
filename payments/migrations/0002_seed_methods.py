"""The five payment methods, INACTIVE until IBA fills in its numbers / bank details in the admin."""
from django.db import migrations

METHODS = [
    ("OM", "Orange Money", "Orange Money",
     "Envoyez le montant exact au numéro marchand IBA ci-dessus, en indiquant votre numéro de réservation. "
     "Notez l'identifiant de la transaction reçu par SMS.",
     "Send the exact amount to the IBA merchant number above, quoting your booking number. "
     "Note the transaction ID you receive by SMS.", True),
    ("MOMO", "MTN Mobile Money", "MTN Mobile Money",
     "Envoyez le montant exact au numéro MoMo IBA ci-dessus, en indiquant votre numéro de réservation. "
     "Notez l'identifiant de la transaction reçu par SMS.",
     "Send the exact amount to the IBA MoMo number above, quoting your booking number. "
     "Note the transaction ID you receive by SMS.", True),
    ("TRANSFER", "Virement bancaire", "Bank transfer",
     "Faites un virement du montant exact sur le compte IBA ci-dessus, avec votre numéro de réservation "
     "dans le libellé. Joignez l'avis de virement.",
     "Transfer the exact amount to the IBA account above, with your booking number in the reference. "
     "Attach the transfer confirmation.", True),
    ("CHEQUE", "Chèque", "Cheque",
     "Libellez le chèque à l'ordre indiqué ci-dessus, déposez-le à l'agence et joignez une photo du chèque.",
     "Make the cheque payable as shown above, drop it at the agency and attach a photo of the cheque.", True),
    ("CASH", "Espèces à l'agence", "Cash at the agency",
     "Payez à l'agence IBA en donnant votre numéro de réservation. L'agent confirme le paiement sur place.",
     "Pay at the IBA agency, quoting your booking number. The agent confirms the payment on the spot.", False),
]


def seed(apps, schema_editor):
    PaymentMethod = apps.get_model("payments", "PaymentMethod")
    for order, (kind, fr, en, ins_fr, ins_en, proof) in enumerate(METHODS):
        PaymentMethod.objects.get_or_create(kind=kind, defaults=dict(
            label_fr=fr, label_en=en, instructions_fr=ins_fr, instructions_en=ins_en,
            requires_proof=proof, is_active=False, order=order))


class Migration(migrations.Migration):
    dependencies = [("payments", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
