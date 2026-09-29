import re
from urllib.parse import quote

from django.conf import settings
from django.db import DatabaseError
from django.utils.functional import lazy

WHATSAPP_HOSTS = ("https://wa.me/", "https://wa.link/", "https://api.whatsapp.com/")
MAP_LINK_HOSTS = ("https://maps.app.goo.gl/", "https://goo.gl/maps/", "https://www.google.com/maps", "https://maps.google.com")


def _s(name, default=""):
    return str(getattr(settings, name, default) or "").strip()


def iba(request):
    """Coordonnées d'IBA disponibles dans tous les templates : {{ iba.email }}, {{ iba.whatsapp_url }}…

    whatsapp_base / whatsapp_supports_text servent à construire un message différent par page
    (ex. la popup "Demander ce service"). Un lien WhatsApp Business du type wa.me/message/XXXX
    n'accepte PAS de texte pré-rempli : seul le format numéro (wa.me/237...) le permet.
    """
    whatsapp = _s("IBA_WHATSAPP")
    default_text = _s("IBA_WHATSAPP_MESSAGE", "Bonjour IBA, j'aimerais avoir des informations.")
    if whatsapp.startswith(WHATSAPP_HOSTS):                 # lien WhatsApp complet (ex. https://wa.me/message/XXXX)
        whatsapp_base = whatsapp
        whatsapp_supports_text = False
    else:                                                    # ou simple numéro : 237600000000
        digits = "".join(ch for ch in whatsapp if ch.isdigit())
        whatsapp_base = f"https://wa.me/{digits}" if digits else ""
        whatsapp_supports_text = bool(digits)
    whatsapp_url = (whatsapp_base + "?text=" + quote(default_text)) if (whatsapp_base and whatsapp_supports_text) else whatsapp_base

    query = _s("IBA_MAP_QUERY")
    embed = _s("IBA_MAP_EMBED_URL")
    match = re.search(r'src="([^"]+)"', embed)               # accepte le code <iframe …> complet ou juste l'adresse
    if match:
        embed = match.group(1)
    if not embed.startswith(("https://www.google.com/maps", "https://maps.google.com")):
        embed = f"https://www.google.com/maps?q={quote(query)}&output=embed" if query else ""

    map_link = _s("IBA_MAP_LINK")                            # lien de partage Google Maps (bouton « Ouvrir dans Google Maps »)
    if not map_link.startswith(MAP_LINK_HOSTS):
        map_link = f"https://www.google.com/maps/search/?api=1&query={quote(query)}" if query else ""

    return {"iba": {
        "email": _s("IBA_EMAIL"),
        "phone": _s("IBA_PHONE"),
        "phone_link": "".join(ch for ch in _s("IBA_PHONE") if ch.isdigit() or ch == "+"),
        "address": _s("IBA_ADDRESS"),
        "hours": _s("IBA_HOURS"),
        "whatsapp_url": whatsapp_url,
        "whatsapp_base": whatsapp_base,
        "whatsapp_supports_text": whatsapp_supports_text,
        "map_src": embed,
        "map_link": map_link,
        "debug": settings.DEBUG,
    }}

# Icônes Material Symbols écrites dans les gabarits, les scripts (menu/close) et le CSS
# (content: "flight_takeoff"). À compléter si un gabarit utilise une nouvelle icône.
TEMPLATE_ICONS = {
    "arrow_drop_down", "arrow_forward", "arrow_right_alt", "calendar_month", "call", "close",
    "confirmation_number", "error", "event_repeat", "expand_more", "flight", "flight_takeoff",
    "info", "location_on", "lock", "loyalty", "mail", "menu", "open_in_new", "person",
    "schedule", "search", "shield", "shop", "smartphone", "support_agent", "sync_alt", "verified",
}
ICON_NAME = re.compile(r"^[a-z0-9_]+$")
ICON_FONT = "https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,400,0,0"


def _icon_font_url():
    from .models import Service

    names = set(TEMPLATE_ICONS)
    try:  # icônes choisies dans l'administration pour les services
        names.update(i for i in Service.objects.filter(is_active=True).values_list("icon", flat=True) if ICON_NAME.match(i or ""))
    except DatabaseError:
        pass
    # Google Fonts exige les noms triés par ordre alphabétique.
    return f"{ICON_FONT}&icon_names={','.join(sorted(names))}&display=block"


def icon_font(request):
    """{{ icon_font_url }} : police d'icônes réduite aux icônes du site (~3 Ko au lieu de ~365 Ko).

    Avec la police complète, les icônes restaient absentes (ou écrites en toutes lettres)
    plusieurs secondes sur une connexion lente. Calculée seulement si le gabarit l'utilise.
    """
    return {"icon_font_url": lazy(_icon_font_url, str)()}
