import re
from urllib.parse import quote

from django.conf import settings


def _s(name, default=""):
    return str(getattr(settings, name, default) or "").strip()


def iba(request):
    """Coordonnées d'IBA disponibles dans tous les templates : {{ iba.email }}, {{ iba.whatsapp_url }}…"""
    digits = "".join(ch for ch in _s("IBA_WHATSAPP") if ch.isdigit())
    text = _s("IBA_WHATSAPP_MESSAGE", "Bonjour IBA, j'aimerais avoir des informations.")
    query = _s("IBA_MAP_QUERY")
    embed = _s("IBA_MAP_EMBED_URL")
    match = re.search(r'src="([^"]+)"', embed)          # accepte le code <iframe …> complet ou juste l'adresse
    if match:
        embed = match.group(1)
    if not embed.startswith(("https://www.google.com/maps", "https://maps.google.com")):
        embed = f"https://www.google.com/maps?q={quote(query)}&output=embed" if query else ""
    return {"iba": {
        "email": _s("IBA_EMAIL"),
        "phone": _s("IBA_PHONE"),
        "phone_link": "".join(ch for ch in _s("IBA_PHONE") if ch.isdigit() or ch == "+"),
        "address": _s("IBA_ADDRESS"),
        "hours": _s("IBA_HOURS"),
        "whatsapp_url": f"https://wa.me/{digits}?text={quote(text)}" if digits else "",
        "map_src": embed,
        "map_link": f"https://www.google.com/maps/search/?api=1&query={quote(query)}" if query else "",
        "debug": settings.DEBUG,
    }}