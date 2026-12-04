from django.core.management.base import BaseCommand

from billing.services import run_daily


class Command(BaseCommand):
    help = "Émet les factures des périodes terminées, les envoie par e-mail et envoie les relances (1 fois par jour)."

    def handle(self, *args, **options):
        r = run_daily()
        self.stdout.write(self.style.SUCCESS(
            f"{r['invoices']} facture(s) émise(s), {r['sent']} envoyée(s), {r['reminders']} relance(s)."))
