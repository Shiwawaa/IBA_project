from django.core.management.base import BaseCommand

from travel.services import SCAN_RETENTION_DAYS, purge_old_scans


class Command(BaseCommand):
    help = f"Supprime les scans de passeport et de visa {SCAN_RETENTION_DAYS} jours après le voyage."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"{purge_old_scans()} carnet(s) purgé(s)."))
