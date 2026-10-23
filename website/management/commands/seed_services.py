from django.core.management.base import BaseCommand

from website.models import Service

# (titre, titre anglais, icône, couleur, image, description, description anglaise)
SERVICES = [
    ("Vols", "Flights", "flight", "blue", "vols.jpg", "Comparez et réservez au meilleur tarif sur les compagnies desservant l'Afrique.", "Compare and book at the best price with airlines serving Africa."),
    ("Hôtels", "Hotels", "hotel", "gold", "hotels.jpg", "Des adresses sélectionnées, du budget au premium, partout sur le continent.", "Selected addresses, from budget to premium, across the continent."),
    ("Circuits", "Tours", "landscape", "green", "circuits.jpg", "Des itinéraires clé en main avec guide francophone et transferts inclus.", "Ready-made itineraries with a bilingual guide and transfers included."),
    ("Croisières", "Cruises", "directions_boat", "blue", "croisieres.jpg", "Explorez les côtes africaines autrement, en toute sérénité.", "Explore the African coast differently, with complete peace of mind."),
    ("Location", "Car rental", "directions_car", "gold", "location.jpg", "Une voiture disponible dès votre arrivée, avec ou sans chauffeur.", "A car available as soon as you arrive, with or without a driver."),
    ("Transferts", "Transfers", "airport_shuttle", "violet", "transferts.jpg", "Un chauffeur vous attend à l'aéroport, où que vous atterrissiez.", "A driver waits for you at the airport, wherever you land."),
    ("Assurance", "Insurance", "verified_user", "green", "assurance.jpg", "Voyagez couvert, sans mauvaise surprise, où que vous soyez.", "Travel covered, with no unpleasant surprises, wherever you are."),
    ("Visa & pèlerinage", "Visa & pilgrimage", "description", "red", "visa.jpg", "Un accompagnement pas à pas pour vos démarches, y compris Hajj & Omra.", "Step-by-step support for your paperwork, including Hajj & Umrah."),
    ("Envoi de colis", "Parcel shipping", "package_2", "blue", "colis.jpg", "Envoyez et recevez vos colis partout dans le monde, en toute sécurité.", "Send and receive your parcels anywhere in the world, safely."),
]


class Command(BaseCommand):
    help = ("Crée les 9 services (dont « Envoi de colis ») et associe à chacun son image. "
            "Ne modifie jamais les textes déjà présents ; ne remplit l'image que si elle est vide.")

    def handle(self, *args, **opts):
        created = updated = 0
        for i, (title, title_en, icon, tone, image, description, description_en) in enumerate(SERVICES):
            obj, new = Service.objects.get_or_create(
                title=title,
                defaults=dict(title_en=title_en, icon=icon, tone=tone, description=description,
                              description_en=description_en, order=i, static_image=image))
            if new:
                created += 1
            elif not obj.static_image and not obj.photo:
                obj.static_image = image
                obj.save(update_fields=["static_image"])
                updated += 1
        self.stdout.write(self.style.SUCCESS(
            f"{created} service(s) créé(s), {updated} image(s) associée(s), {Service.objects.count()} au total."))