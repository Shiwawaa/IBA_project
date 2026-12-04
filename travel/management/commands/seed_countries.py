from django.core.management.base import BaseCommand, CommandError

from travel.models import Country


class Command(BaseCommand):
    help = ("Charge tous les pays (noms FR/EN, monnaie), NON publiés. Les conditions d'entrée (visa, "
            "vaccins…) sont saisies et vérifiées par IBA dans l'administration : rien n'est deviné.")

    def handle(self, *args, **options):
        try:
            from babel import Locale
            from babel.numbers import get_currency_name, get_territory_currencies
        except ImportError:
            raise CommandError("Installez d'abord le paquet :  pip install babel") from None
        fr, en = Locale("fr").territories, Locale("en").territories
        created = 0
        for code, name_fr in fr.items():
            if len(code) != 2 or not code.isalpha() or code in ("EU", "EZ", "UN", "ZZ", "QO", "XA", "XB", "XK"):
                continue
            currencies = get_territory_currencies(code)
            currency = f"{get_currency_name(currencies[0], locale='fr')} ({currencies[0]})" if currencies else ""
            _country, was_created = Country.objects.get_or_create(
                code=code, defaults={"name_fr": name_fr, "name_en": en.get(code, name_fr), "currency": currency})
            created += was_created
        total = Country.objects.count()
        self.stdout.write(self.style.SUCCESS(f"{created} pays ajoutés ({total} au total), non publiés."))
