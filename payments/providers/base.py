"""What every online payment provider must implement (CinetPay, Campay, Orange Money / MTN APIs…).

A provider is ONE class in payments/providers/<code>.py, registered with @register. The rest of the site
(pages, console, receipts, invoices, visas) never changes when a provider is added.

Non-negotiable rules, enforced by payments/online.py, not by each provider:
- the browser's return page NEVER marks anything paid;
- a notification is only a hint: it must pass the provider's signature check, and the payment is
  confirmed only after a server-to-server status query (fetch_status) says SUCCESS;
- the amount and currency reported by the provider must match the attempt exactly;
- one provider transaction can pay only one attempt (database constraint), and confirming is
  idempotent: a replayed notification changes nothing.
"""
from dataclasses import dataclass

from django.http import HttpResponse

SUCCESS, FAILED, PENDING = "SUCCESS", "FAILED", "PENDING"


class ProviderError(Exception):
    """The provider could not be reached or refused the request (network, credentials, configuration)."""


class InvalidNotification(Exception):  # noqa: N818  (name used in every provider)
    """A notification failed the signature / format check: it is ignored."""


@dataclass(frozen=True)
class StartResult:
    checkout_url: str                 # where to send the customer
    external_id: str | None = None    # provider's transaction id, if known at this point


@dataclass(frozen=True)
class Notification:
    reference: str | None             # OUR reference (ProviderTransaction.reference), if the provider sends it
    external_id: str | None = None    # the provider's id


@dataclass(frozen=True)
class StatusResult:
    status: str                       # SUCCESS, FAILED or PENDING (normalised by the provider class)
    amount_xaf: int | None = None     # amount the provider says was paid
    currency: str | None = None
    external_id: str | None = None
    raw_status: str = ""              # provider's own wording, kept for the console


class PaymentProvider:
    code = ""              # short, lower-case, stable: used in URLs and in PaymentMethod.provider
    label = ""
    online = True          # False only for the manual provider (no redirection, staff check)

    def __init__(self, config):
        """`config`: this provider's entry in settings.PAYMENT_PROVIDERS (keys, secrets, mode…)."""
        self.config = config or {}

    def start(self, transaction, *, return_url, notify_url, customer_email="", description=""):
        """Create the payment at the provider. Return a StartResult. Raise ProviderError on failure."""
        raise NotImplementedError

    def parse_notification(self, request):
        """Check the signature and read which transaction it is about. Return a Notification.

        Raise InvalidNotification if the signature or format is wrong. Never trust the status it claims.
        """
        raise NotImplementedError

    def fetch_status(self, transaction):
        """Ask the provider, server to server, what really happened. Return a StatusResult."""
        raise NotImplementedError

    def notification_response(self, accepted):
        """Body some providers require as an acknowledgement. Default: 200 "OK" or 400."""
        return HttpResponse("OK" if accepted else "INVALID", status=200 if accepted else 400,
                            content_type="text/plain")
