"""Simulated online provider, for development and automated tests ONLY.

It behaves like a real one: a hosted "payment page", a signed notification, and a server-to-server
status that is the only thing trusted. Its "bank side" is kept in the Django cache.
Enabled only when settings.PAYMENT_PROVIDERS contains "test" (dev settings do; production never should).
"""
import hashlib
import hmac
import json

from django.core.cache import cache
from django.urls import reverse

from . import register
from .base import (
    PENDING,
    InvalidNotification,
    Notification,
    PaymentProvider,
    StartResult,
    StatusResult,
)

CACHE_PREFIX = "test-provider:"


def _sign(secret, body):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@register
class TestProvider(PaymentProvider):
    code = "test"
    label = "Prestataire de test (développement)"

    # ---------------------------------------------------------- "provider side"
    def settle(self, reference, outcome, amount_xaf):
        """What the customer did on the simulated page (SUCCESS / FAILED)."""
        cache.set(CACHE_PREFIX + reference, {"status": outcome, "amount": amount_xaf}, 3600)

    def signed_notification(self, reference):
        """Body + signature the provider would POST to our notification URL."""
        body = json.dumps({"reference": reference, "status": "whatever-not-trusted"}).encode()
        return body, _sign(self.config["secret"], body)

    # ------------------------------------------------------------ provider API
    def start(self, transaction, *, return_url, notify_url, customer_email="", description=""):
        cache.set(CACHE_PREFIX + transaction.reference, {"status": PENDING, "amount": transaction.amount_xaf}, 3600)
        return StartResult(checkout_url=reverse("payments:test_provider_page", args=[transaction.reference]),
                           external_id=f"TEST-{transaction.reference}")

    def parse_notification(self, request):
        signature = request.headers.get("X-Test-Signature", "")
        if not hmac.compare_digest(signature, _sign(self.config["secret"], request.body)):
            raise InvalidNotification("bad signature")
        try:
            data = json.loads(request.body)
        except ValueError:
            raise InvalidNotification("bad body") from None
        return Notification(reference=data.get("reference"))

    def fetch_status(self, transaction):
        state = cache.get(CACHE_PREFIX + transaction.reference) or {"status": PENDING, "amount": None}
        return StatusResult(status=state["status"], amount_xaf=state["amount"], currency="XAF",
                            external_id=f"TEST-{transaction.reference}", raw_status=state["status"].lower())
