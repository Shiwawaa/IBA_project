from django.core.management.base import BaseCommand, CommandError

from booking.models import Airport

# Airports listed first (curated data: accents, common names).
PRIORITY = [
    ("DLA", "Douala", "Douala International", "Cameroun"),
    ("NSI", "Yaoundé", "Yaoundé Nsimalen International", "Cameroun"),
    ("GOU", "Garoua", "Garoua International", "Cameroun"),
    ("MVR", "Maroua", "Maroua Salak", "Cameroun"),
    ("NGE", "Ngaoundéré", "Ngaoundéré", "Cameroun"),
    ("BFX", "Bafoussam", "Bafoussam", "Cameroun"),
    ("BTA", "Bertoua", "Bertoua", "Cameroun"),
    ("NDJ", "N'Djamena", "N'Djamena Hassan Djamous", "Tchad"),
    ("LBV", "Libreville", "Libreville Léon-Mba", "Gabon"),
    ("SSG", "Malabo", "Malabo International", "Guinée équatoriale"),
    ("BGF", "Bangui", "Bangui M'Poko", "Centrafrique"),
    ("BZV", "Brazzaville", "Brazzaville Maya-Maya", "Congo"),
    ("FIH", "Kinshasa", "Kinshasa N'djili", "RD Congo"),
    ("ABJ", "Abidjan", "Abidjan Félix-Houphouët-Boigny", "Côte d'Ivoire"),
    ("LFW", "Lomé", "Lomé Gnassingbé Eyadéma", "Togo"),
    ("COO", "Cotonou", "Cotonou Cadjehoun", "Bénin"),
    ("LOS", "Lagos", "Lagos Murtala Muhammed", "Nigéria"),
    ("ACC", "Accra", "Accra Kotoka", "Ghana"),
    ("DSS", "Dakar", "Dakar Blaise Diagne", "Sénégal"),
    ("CMN", "Casablanca", "Casablanca Mohammed V", "Maroc"),
    ("CDG", "Paris", "Paris Charles de Gaulle", "France"),
    ("BRU", "Bruxelles", "Bruxelles National", "Belgique"),
    ("IST", "Istanbul", "Istanbul Airport", "Turquie"),
    ("DXB", "Dubaï", "Dubaï International", "Émirats arabes unis"),
]


class Command(BaseCommand):
    help = "Charge tous les aéroports du monde ayant un code IATA (données de référence, sans vols)."

    def handle(self, *args, **opts):
        try:
            import airportsdata
            from babel import Locale
        except ImportError:
            raise CommandError("Installez d'abord les paquets :  pip install airportsdata babel") from None
        countries = Locale("fr").territories
        objs = []
        for code, a in airportsdata.load("IATA").items():
            if len(code) != 3 or not code.isalpha():
                continue
            name = a["name"].strip()
            city = (a.get("city") or "").strip() or name.replace(" Airport", "").strip()
            country = countries.get(a["country"], a["country"])
            objs.append(Airport(code=code.upper(), city=city, name=name, country=country,
                                country_code=(a["country"] or "").upper()[:2],
                                search_text=Airport.make_search_text(code, city, name, country)))
        # is_active and priority are not overwritten for airports that already exist.
        Airport.objects.bulk_create(
            objs, batch_size=500, update_conflicts=True, unique_fields=["code"],
            update_fields=["city", "name", "country", "country_code", "search_text"],
        )
        for code, city, name, country in PRIORITY:
            Airport.objects.update_or_create(
                code=code, defaults=dict(city=city, name=name, country=country, priority=1))
        self.stdout.write(self.style.SUCCESS(f"{Airport.objects.count()} aéroports disponibles."))
