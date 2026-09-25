import re
from urllib.parse import quote

from django.conf import settings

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