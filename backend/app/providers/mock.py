"""Local adapter: nothing leaves the machine. Outcomes are driven by /v1/dev/payments/{id}/simulate
or by posting a JSON event to the provider webhook route."""
from __future__ import annotations

import json
from typing import Mapping

from .base import (
    CreatePaymentInput,
    NormalizedEvent,
    ProviderError,
    ProviderPayment,
    ProviderRefund,
    RefundInput,
    WebhookVerificationError,
)


class MockAdapter:
    name = "mock"
    methods = frozenset({"card_tap", "upi_qr", "upi_intent", "taptap"})

    def create_payment(self, data: CreatePaymentInput) -> ProviderPayment:
        if data.amount_minor == 13:  # lets tests and the app exercise the provider-error path
            raise ProviderError("mock provider rejected amount 13")
        ref = f"mock_{data.payment_id}"
        if data.method == "taptap":  # the customer approves on their own phone
            return ProviderPayment(ref, None, {"type": "await_customer"})
        if data.method == "card_tap":
            return ProviderPayment(ref, f"mock_secret_{data.payment_id}", {"type": "collect_tap", "sdk": "mock"})
        intent = (
            f"upi://pay?pa=mock@tappay&pn=TapPay&am={data.amount_minor / 100:.2f}"
            f"&cu={data.currency}&tn={data.payment_id}"
        )
        return ProviderPayment(ref, None, {"type": "show_qr", "intent_url": intent})

    def cancel(self, provider_ref: str, merchant_account_id: str | None, device_id: str | None = None) -> None:
        return None

    def refund(self, data: RefundInput) -> ProviderRefund:
        return ProviderRefund(f"mockref_{data.refund_id}", "succeeded")

    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> NormalizedEvent:
        try:
            raw = json.loads(body)
            return NormalizedEvent(
                event_id=raw["event_id"],
                kind=raw["kind"],
                payment_id=raw.get("payment_id"),
                provider_ref=raw.get("provider_ref"),
                refund_id=raw.get("refund_id"),
                failure_reason=raw.get("failure_reason"),
            )
        except (ValueError, KeyError) as exc:
            raise WebhookVerificationError(f"bad mock event: {exc}") from exc

    def connection_token(self, merchant_account_id: str | None) -> str:
        return "mock_connection_token"
