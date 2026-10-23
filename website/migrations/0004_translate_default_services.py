from django.db import migrations

TRANSLATIONS = {
    "Vols": ("Flights", "Compare and book at the best price with airlines serving Africa."),
    "Hôtels": ("Hotels", "Selected addresses, from budget to premium, across the continent."),
    "Circuits": ("Tours", "Ready-made itineraries with a bilingual guide and transfers included."),
    "Croisières": ("Cruises", "Explore the African coast differently, with complete peace of mind."),
    "Location": ("Car rental", "A car available as soon as you arrive, with or without a driver."),
    "Transferts": ("Transfers", "A driver waits for you at the airport, wherever you land."),
    "Assurance": ("Insurance", "Travel covered, with no unpleasant surprises, wherever you are."),
    "Visa & pèlerinage": ("Visa & pilgrimage", "Step-by-step support for your paperwork, including Hajj & Umrah."),
    "Envoi de colis": ("Parcel shipping", "Send and receive your parcels anywhere in the world, safely."),
}


def forwards(apps, schema_editor):
    Service = apps.get_model("website", "Service")
    for title, (title_en, description_en) in TRANSLATIONS.items():
        for service in Service.objects.filter(title=title):
            changed = []
            if not service.title_en:
                service.title_en = title_en
                changed.append("title_en")
            if not service.description_en:
                service.description_en = description_en
                changed.append("description_en")
            if changed:
                service.save(update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [("website", "0003_service_description_en_service_details_en_and_more")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
