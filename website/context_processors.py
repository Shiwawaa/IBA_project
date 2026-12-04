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
    if whatsapp.startswith(WHATSAPP_HOSTS):                 # full WhatsApp link (e.g. https://wa.me/message/XXXX)
        whatsapp_base = whatsapp
        whatsapp_supports_text = False
    else:                                                    # or a plain number: 237600000000
        digits = "".join(ch for ch in whatsapp if ch.isdigit())
        whatsapp_base = f"https://wa.me/{digits}" if digits else ""
        whatsapp_supports_text = bool(digits)
    whatsapp_url = whatsapp_base
    if whatsapp_base and whatsapp_supports_text:
        whatsapp_url = whatsapp_base + "?text=" + quote(default_text)

    query = _s("IBA_MAP_QUERY")
    embed = _s("IBA_MAP_EMBED_URL")
    match = re.search(r'src="([^"]+)"', embed)               # accepts the full <iframe …> code or just the URL
    if match:
        embed = match.group(1)
    if not embed.startswith(("https://www.google.com/maps", "https://maps.google.com")):
        embed = f"https://www.google.com/maps?q={quote(query)}&output=embed" if query else ""

    map_link = _s("IBA_MAP_LINK")                            # Google Maps share link (the "Open in Google Maps" button)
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

# Material Symbols icons used in templates, scripts (menu/close) and CSS
# (content: "flight_takeoff"). Add to this list if a template uses a new icon.
TEMPLATE_ICONS = {
    "add_circle", "arrow_drop_down", "arrow_forward", "arrow_right_alt", "calendar_month", "call", "close",
    "confirmation_number", "error", "event_repeat", "expand_more", "flight", "flight_takeoff",
    "info", "location_on", "lock", "loyalty", "mail", "menu", "open_in_new", "person", "receipt_long",
    "schedule", "search", "shield", "shop", "smartphone", "support_agent", "sync_alt", "verified",
}
ICON_NAME = re.compile(r"^[a-z0-9_]+$")
ICON_FONT = "https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,400,0,0"


def _icon_font_url():
    from .models import Service

    names = set(TEMPLATE_ICONS)
    try:  # icônes choisies dans l'administration pour les services
        icons = Service.objects.filter(is_active=True).values_list("icon", flat=True)
        names.update(i for i in icons if ICON_NAME.match(i or ""))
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


# Pages where customers fill something in and may get stuck: the WhatsApp help bubble appears after
# HELP_IDLE_SECONDS without any action there (see website/static/website/js/help.js).
HELP_IDLE_VIEWS = {
    "booking:checkout", "payments:pay", "payments:pay_invoice", "travel:notebook",
    "visas:new", "visas:application", "accounts:signup",
}
HELP_IDLE_SECONDS = 90


def help_widget(request):
    """{{ help_widget.idle }}: seconds of inactivity before offering help on this page (0 = never)."""
    match = getattr(request, "resolver_match", None)
    view = match.view_name if match else ""
    return {"help_widget": {"idle": HELP_IDLE_SECONDS if view in HELP_IDLE_VIEWS else 0}}
