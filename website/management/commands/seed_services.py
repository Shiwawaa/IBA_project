from django.core.management.base import BaseCommand

from website.models import Service

# (titre, icône de secours, couleur, image du dossier static/website/img/services/, description)
SERVICES = [
    ("Vols", "flight", "blue", "vols.jpg", "Comparez et réservez au meilleur tarif sur les compagnies desservant l'Afrique."),
    ("Hôtels", "hotel", "gold", "hotels.jpg", "Des adresses sélectionnées, du budget au premium, partout sur le continent."),
    ("Circuits", "landscape", "green", "circuits.jpg", "Des itinéraires clé en main avec guide francophone et transferts inclus."),
    ("Croisières", "directions_boat", "blue", "croisieres.jpg", "Explorez les côtes africaines autrement, en toute sérénité."),
    ("Location", "directions_car", "gold", "location.jpg", "Une voiture disponible dès votre arrivée, avec ou sans chauffeur."),
    ("Transferts", "airport_shuttle", "violet", "transferts.jpg", "Un chauffeur vous attend à l'aéroport, où que vous atterrissiez."),
    ("Assurance", "verified_user", "green", "assurance.jpg", "Voyagez couvert, sans mauvaise surprise, où que vous soyez."),
    ("Visa & pèlerinage", "description", "red", "visa.jpg", "Un accompagnement pas à pas pour vos démarches, y compris Hajj & Omra."),
    ("Envoi de colis", "package_2", "blue", "colis.jpg", "Envoyez et recevez vos colis partout dans le monde, en toute sécurité."),
]


class Command(BaseCommand):
    help = ("Crée les 9 services (dont « Envoi de colis ») et associe à chacun son image. "
            "Ne modifie jamais les textes déjà présents ; ne remplit l'image que si elle est vide.")

    def handle(self, *args, **opts):
        created = updated = 0
        for i, (title, icon, tone, image, description) in enumerate(SERVICES):
            obj, new = Service.objects.get_or_create(
                title=title,
                defaults=dict(icon=icon, tone=tone, description=description, order=i, static_image=image))
            if new:
                created += 1
            elif not obj.static_image and not obj.photo:
                obj.static_image = image
                obj.save(update_fields=["static_image"])
                updated += 1
        self.stdout.write(self.style.SUCCESS(
            f"{created} service(s) créé(s), {updated} image(s) associée(s), {Service.objects.count()} au total."))