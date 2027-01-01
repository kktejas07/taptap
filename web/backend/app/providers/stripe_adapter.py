"""Stripe Terminal adapter (Tap to Pay on Android and iPhone).

The phone's Stripe Terminal SDK reads the card and confirms the PaymentIntent. This adapter only
creates the PaymentIntent, hands the client_secret to the app, and turns Stripe's webhooks into
our normalised events. Webhook event names below follow Stripe's documented PaymentIntent and
Refund events; verify against a Stripe test account before going live.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Mapping

import httpx

from .base import (
    CreatePaymentInput,
    NormalizedEvent,
    ProviderError,
    ProviderPayment,
    ProviderRefund,
    ProviderUnclear,
    RefundInput,
    WebhookVerificationError,
    unreachable,
)

SIGNATURE_TOLERANCE_SECONDS = 300


class StripeAdapter:
    name = "stripe"
    methods = frozenset({"card_tap"})

    def __init__(self, secret_key: str, webhook_secret: str, api_base: str = "https://api.stripe.com",
                 client: httpx.Client | None = None):
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret
        self.api_base = api_base.rstrip("/")
        self.client = client or httpx.Client(timeout=15)

    # ---- HTTP -------------------------------------------------------------------------------
    def _post(self, path: str, data: dict, account: str | None, idem: str | None = None) -> dict:
        return self._request("POST", path, account, data=data, idem=idem)

    def _request(self, method: str, path: str, account: str | None, data: dict | None = None, idem: str | None = None,
                 params: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self.secret_key}"}
        if account:
            headers["Stripe-Account"] = account
        if idem:
            headers["Idempotency-Key"] = idem
        try:
            resp = self.client.request(method, f"{self.api_base}{path}", data=data, params=params, headers=headers)
        except httpx.HTTPError as exc:
            raise unreachable("stripe", exc, changes_something=method != "GET") from exc
        try:
            body = resp.json() if resp.content else {}
        except ValueError:  # a proxy/gateway error page, not JSON: report the status line below, not a 500
            body = {}
        if resp.status_code >= 400:
            message = (body.get("error") or {}).get("message", resp.text[:200])
            kind = ProviderUnclear if resp.status_code >= 500 and method != "GET" else ProviderError
            raise kind(f"stripe {resp.status_code}: {message}")
        return body

    # ---- Adapter interface ------------------------------------------------------------------
    def create_payment(self, data: CreatePaymentInput) -> ProviderPayment:
        form = {
            "amount": str(data.amount_minor),
            "currency": data.currency.lower(),
            "payment_method_types[]": "card_present",
            "capture_method": "automatic",
            "metadata[payment_id]": data.payment_id,
        }
        if data.reference:
            form["metadata[reference]"] = data.reference
        body = self._post("/v1/payment_intents", form, data.merchant_account_id, idem=data.payment_id)
        # Test keys get the SDK's simulated reader, so manual testing needs no physical card or eligible phone.
        simulated = self.secret_key.startswith("sk_test_")
        return ProviderPayment(body["id"], body.get("client_secret"),
                               {"type": "collect_tap", "sdk": "stripe_terminal", "simulated": simulated})

    def cancel(self, provider_ref: str, merchant_account_id: str | None, device_id: str | None = None) -> None:
        self._post(f"/v1/payment_intents/{provider_ref}/cancel", {}, merchant_account_id)

    def refund(self, data: RefundInput) -> ProviderRefund:
        body = self._post(
            "/v1/refunds",
            {
                "payment_intent": data.payment_provider_ref,
                "amount": str(data.amount_minor),
                "metadata[refund_id]": data.refund_id,
            },
            data.merchant_account_id,
            idem=data.refund_id,
        )
        return self._refund_result(body)

    @staticmethod
    def _refund_result(body: dict) -> ProviderRefund:
        status = body.get("status")
        state = "succeeded" if status == "succeeded" else "failed" if status in ("failed", "canceled") else "pending"
        return ProviderRefund(body.get("id"), state)

    def find_refund(self, data: RefundInput) -> ProviderRefund | None:
        """Whether a refund we are unsure about exists at Stripe. None = Stripe never made it."""
        body = self._request("GET", "/v1/refunds", data.merchant_account_id,
                             params={"payment_intent": data.payment_provider_ref, "limit": "100"})
        for item in body.get("data") or []:
            if (item.get("metadata") or {}).get("refund_id") == data.refund_id:
                return self._refund_result(item)
        return None

    def connection_token(self, merchant_account_id: str | None) -> str:
        return self._post("/v1/terminal/connection_tokens", {}, merchant_account_id)["secret"]

    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> NormalizedEvent:
        self._verify_signature(headers.get("stripe-signature", ""), body)
        event = json.loads(body)
        obj = (event.get("data") or {}).get("object") or {}
        etype = event.get("type", "")
        eid = event["id"]

        if etype == "payment_intent.succeeded":
            return NormalizedEvent(eid, "payment.captured", self._pid(obj), obj.get("id"))
        if etype == "payment_intent.payment_failed":
            reason = (obj.get("last_payment_error") or {}).get("message")
            return NormalizedEvent(eid, "payment.declined", self._pid(obj), obj.get("id"), failure_reason=reason)
        if etype == "payment_intent.canceled":
            return NormalizedEvent(eid, "payment.cancelled", self._pid(obj), obj.get("id"))
        if etype in ("refund.created", "refund.updated", "refund.failed"):
            status = obj.get("status")
            kind = "refund.succeeded" if status == "succeeded" else "refund.failed" if status in ("failed", "canceled") else "ignored"
            return NormalizedEvent(
                eid, kind, refund_id=(obj.get("metadata") or {}).get("refund_id"), refund_provider_ref=obj.get("id"),
                failure_reason=obj.get("failure_reason"), provider_ref=obj.get("payment_intent"), amount_minor=obj.get("amount"),
            )
        return NormalizedEvent(eid, "ignored")

    @staticmethod
    def _pid(obj: dict) -> str | None:
        return (obj.get("metadata") or {}).get("payment_id")

    def _verify_signature(self, header: str, body: bytes) -> None:
        """Stripe-Signature: t=<unix>,v1=<hex hmac-sha256 of '<t>.<body>'>[,v1=...]"""
        if not self.webhook_secret:
            raise WebhookVerificationError("stripe webhook secret not configured")
        parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
        timestamp = next((v for k, v in parts if k == "t"), None)
        signatures = [v for k, v in parts if k == "v1"]
        if not timestamp or not signatures:
            raise WebhookVerificationError("missing stripe signature")
        if abs(time.time() - int(timestamp)) > SIGNATURE_TOLERANCE_SECONDS:
            raise WebhookVerificationError("stripe signature timestamp outside tolerance")
        expected = hmac.new(self.webhook_secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected, s) for s in signatures):
            raise WebhookVerificationError("stripe signature mismatch")
