"""Routes a (merchant country, payment method) pair to a provider adapter."""
from __future__ import annotations

from ..config import get_settings
from .base import ProviderAdapter
from .mock import MockAdapter
from .phonepe_adapter import PhonePeAdapter
from .razorpay_adapter import RazorpayAdapter
from .stripe_adapter import StripeAdapter


class MethodUnavailable(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# Countries where Stripe lists Tap to Pay; confirm against Stripe's regional table before launch.
STRIPE_TAP_COUNTRIES = {
    "US", "CA", "GB", "AU", "NZ", "SG", "HK",
    "AT", "BE", "CZ", "DK", "FI", "FR", "DE", "IE", "IT", "LU", "NL", "NO", "PL", "PT", "ES", "SE", "CH",
}

_adapters: dict[str, ProviderAdapter] = {}


def install_adapter(adapter: ProviderAdapter) -> None:
    """Register or replace an adapter instance (tests, custom wiring)."""
    _adapters[adapter.name] = adapter


def get_adapter(name: str) -> ProviderAdapter:
    if name in _adapters:
        return _adapters[name]
    s = get_settings()
    if name == "mock":
        adapter: ProviderAdapter = MockAdapter()
    elif name == "stripe":
        adapter = StripeAdapter(s.stripe_secret_key, s.stripe_webhook_secret, s.stripe_api_base)
    elif name == "phonepe":
        adapter = PhonePeAdapter(
            s.phonepe_client_id, s.phonepe_client_version, s.phonepe_client_secret,
            s.phonepe_webhook_username, s.phonepe_webhook_password, s.phonepe_env,
        )
    elif name == "razorpay":
        adapter = RazorpayAdapter(s.razorpay_key_id, s.razorpay_key_secret, s.razorpay_webhook_secret, route=s.razorpay_route)
    else:
        raise KeyError(name)
    _adapters[name] = adapter
    return adapter


def resolve_adapter(country: str, method: str) -> ProviderAdapter:
    country = country.upper()
    if get_settings().provider_mode == "mock":
        return get_adapter("mock")

    if method == "taptap":
        raise MethodUnavailable("method_unavailable", "Paying with Tap Tap is not available yet in live mode")
    if method in ("upi_qr", "upi_intent"):
        if country != "IN":
            raise MethodUnavailable("method_unavailable", f"{method} is only available in India")
        gateway = get_settings().india_upi_provider
        if gateway not in ("razorpay", "phonepe"):
            raise MethodUnavailable("method_unavailable", f"unknown UPI gateway {gateway}")
        adapter = get_adapter(gateway)
        if method not in adapter.methods:
            raise MethodUnavailable("method_unavailable", f"{gateway} does not support {method}")
        return adapter
    if method == "card_tap":
        extra = {c.strip().upper() for c in get_settings().stripe_extra_tap_countries.split(",") if c.strip()}
        if country in STRIPE_TAP_COUNTRIES or country in extra:
            return get_adapter("stripe")
        if country == "IN":
            raise MethodUnavailable("method_unavailable", "card tap in India needs a SoftPOS partner that is not configured yet")
        raise MethodUnavailable("method_unavailable", f"card tap is not available in {country}")
    raise MethodUnavailable("method_unavailable", f"unknown method {method}")
