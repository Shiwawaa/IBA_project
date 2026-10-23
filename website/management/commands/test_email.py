from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Envoie un e-mail de test à IBA_EMAIL pour vérifier la configuration SMTP."

    def handle(self, *args, **options):
        if not getattr(settings, "IBA_SMTP_READY", False):
            self.stderr.write(self.style.ERROR(
                "SMTP non configuré : définissez IBA_SMTP_USER et IBA_SMTP_PASSWORD "
                "(mot de passe d'application Gmail)."))
            return

        sent = send_mail(
            subject="[IBA] Test de configuration e-mail",
            message="Si vous recevez ce message, l'envoi des e-mails fonctionne.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[settings.IBA_EMAIL],
        )
        if sent:
            self.stdout.write(self.style.SUCCESS(f"E-mail de test envoyé à {settings.IBA_EMAIL}."))
        else:
            self.stderr.write(self.style.ERROR("L'e-mail n'a pas pu être envoyé."))
