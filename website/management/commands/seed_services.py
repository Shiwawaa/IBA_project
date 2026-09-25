from django.core.management.base import BaseCommand

from website.models import Service

SERVICES = [
    ("Vols", "flight", "blue", "Comparez et réservez au meilleur tarif sur les compagnies desservant l'Afrique."),
    ("Hôtels", "hotel", "gold", "Des adresses sélectionnées, du budget au premium, partout sur le continent."),
    ("Circuits", "landscape", "green", "Des itinéraires clé en main avec guide francophone et transferts inclus."),
    ("Croisières", "directions_boat", "blue", "Explorez les côtes africaines autrement, en toute sérénité."),
    ("Location", "directions_car", "gold", "Une voiture disponible dès votre arrivée, avec ou sans chauffeur."),
    ("Transferts", "airport_shuttle", "violet", "Un chauffeur vous attend à l'aéroport, où que vous atterrissiez."),
    ("Assurance", "verified_user", "green", "Voyagez couvert, sans mauvaise surprise, où que vous soyez."),
    ("Visa & pèlerinage", "description", "red", "Un accompagnement pas à pas pour vos démarches, y compris Hajj & Omra."),
    ("Envoi de colis", "package_2", "blue", "Envoyez et recevez vos colis partout dans le monde, en toute sécurité."),
]


class Command(BaseCommand):
    help = "Crée les 9 services de la page d'accueil (sans écraser ceux qui existent déjà)."

    def handle(self, *args, **opts):
        created = 0
        for i, (title, icon, tone, description) in enumerate(SERVICES):
            _, new = Service.objects.get_or_create(
                title=title, defaults=dict(icon=icon, tone=tone, description=description, order=i))
            created += new
        self.stdout.write(self.style.SUCCESS(f"{created} service(s) créé(s), {Service.objects.count()} au total."))