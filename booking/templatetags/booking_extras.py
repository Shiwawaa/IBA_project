from decimal import ROUND_HALF_UP, Decimal

from django import template

from ..services import XAF_PER_EUR

register = template.Library()
NNBSP, NBSP = "\u202f", "\u00a0"


@register.filter
def price(xaf, currency="XAF"):
    try:
        xaf = int(xaf)
    except (TypeError, ValueError):
        return ""
    if currency == "EUR":
        eur = (Decimal(xaf) / XAF_PER_EUR).quantize(Decimal("0.01"), ROUND_HALF_UP)
        return f"{eur:,.2f}".replace(",", NNBSP).replace(".", ",") + NBSP + "€"
    return f"{xaf:,}".replace(",", NNBSP) + NBSP + "XAF"


@register.filter
def mul(a, b):
    try:
        return int(a) * int(b)
    except (TypeError, ValueError):
        return 0
