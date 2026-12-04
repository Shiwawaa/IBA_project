"""Payment providers: one class per provider, chosen per payment method (PaymentMethod.provider).

    from payments import providers
    provider = providers.get("cinetpay")      # configured instance, or ProviderError if not configured

Adding a provider: see docs/PAYMENT_PROVIDERS.md.
"""
from django.conf import settings

from .base import (  # noqa: F401  (public API of the package)
    FAILED,
    PENDING,
    SUCCESS,
    InvalidNotification,
    Notification,
    PaymentProvider,
    ProviderError,
    StartResult,
    StatusResult,
)

_REGISTRY = {}


def register(cls):
    """Class decorator: make a provider class known by its `code`."""
    if not cls.code or cls.code in _REGISTRY:
        raise ValueError(f"Provider code missing or duplicated: {cls.code!r}")
    _REGISTRY[cls.code] = cls
    return cls


def known_codes():
    _load()
    return sorted(_REGISTRY)


def configured_codes():
    """Providers that are both implemented and configured in settings.PAYMENT_PROVIDERS."""
    _load()
    return sorted(code for code in _REGISTRY if code in getattr(settings, "PAYMENT_PROVIDERS", {}))


def get(code):
    _load()
    cls = _REGISTRY.get(code)
    config = getattr(settings, "PAYMENT_PROVIDERS", {}).get(code)
    if cls is None or config is None:
        raise ProviderError(f"Payment provider not available: {code!r}")
    return cls(config)


def is_online(code):
    _load()
    cls = _REGISTRY.get(code)
    return bool(cls and cls.online)


_loaded = False


def _load():
    """Import every provider module once (each registers itself)."""
    global _loaded
    if _loaded:
        return
    from . import manual, test_provider  # noqa: F401  (add new provider modules here)
    _loaded = True
