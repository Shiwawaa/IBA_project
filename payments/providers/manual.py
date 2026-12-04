from . import register
from .base import PaymentProvider


@register
class ManualProvider(PaymentProvider):
    """Paid outside the site (OM / MoMo transfer, bank transfer, cheque…); IBA staff check and decide."""

    code = "manual"
    label = "Manuel (vérifié par IBA)"
    online = False
