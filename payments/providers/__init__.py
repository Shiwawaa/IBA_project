"""Payment providers.

Today only ManualProvider exists: the customer pays OM / MoMo / transfer outside the site and IBA staff
confirm in the console. Phase 7 adds a real provider (NotchPay, CinetPay, Campay…) as a new class here.

Rules any provider must follow (see payments/services.py):
- the browser's return page NEVER marks anything paid;
- a callback is accepted only if its signature is valid AND a server-to-server status query confirms it;
- confirmation goes through services.confirm_payment(), which is idempotent (a replayed callback is harmless).
"""


class PaymentProvider:
    """Interface of an online payment provider."""

    code = ""

    def start(self, payment, request):
        """Begin a payment; return the URL (or instructions) to send the customer to."""
        raise NotImplementedError

    def verify_callback(self, request):
        """Check the provider's signature; return the provider's transaction id, or None if invalid."""
        raise NotImplementedError

    def fetch_status(self, transaction_id):
        """Ask the provider, server to server, whether the transaction succeeded: "SUCCESS", "FAILED" or "PENDING"."""
        raise NotImplementedError


class ManualProvider(PaymentProvider):
    """Payment made outside the site; IBA staff check it and decide in the console."""

    code = "manual"

    def start(self, payment, request):
        return None   # the payment page shows IBA's numbers / bank details instead
