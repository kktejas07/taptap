"""PhonePe Payment Gateway adapter for UPI QR and UPI intent (India).

Endpoints, headers and field names follow PhonePe's Custom Checkout API documentation:
  - OAuth token (form-encoded client_credentials), then `Authorization: O-Bearer <token>`
  - POST /payments/v2/pay with paymentFlow.paymentMode.type UPI_QR or UPI_INTENT
  - POST /payments/v2/refund
  - Webhooks pg.order.completed / pg.order.failed / pg.refund.completed / pg.refund.failed,
    authorised with the Authorization header = SHA256("username:password").
PhonePe documents no cancel API, so cancel is local only and the order expires on its own; a
late capture on a cancelled payment is flagged for review by the payment service.
Not yet run against the PhonePe sandbox: it needs merchant credentials and the PhonePe test app.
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

HOSTS = {
    "sandbox": {
        "api": "https://api-preprod.phonepe.com/apis/pg-sandbox",
        "token": "https://api-preprod.phonepe.com/apis/pg-sandbox/v1/oauth/token",
    },
    "production": {
        "api": "https://api.phonepe.com/apis/pg",
        "token": "https://api.phonepe.com/apis/identity-manager/v1/oauth/token",
    },
}

MODE_BY_METHOD = {"upi_qr": "UPI_QR", "upi_intent": "UPI_INTENT"}
MIN_AMOUNT_PAISE = 100  # PhonePe minimum for pay and refund


class PhonePeAdapter:
    name = "phonepe"
    methods = frozenset(MODE_BY_METHOD)

    def __init__(self, client_id: str, client_version: str, client_secret: str,
                 webhook_username: str, webhook_password: str, env: str = "sandbox",
                 client: httpx.Client | None = None):
        self.client_id, self.client_version, self.client_secret = client_id, client_version, client_secret
        self.webhook_username, self.webhook_password = webhook_username, webhook_password
        self.hosts = HOSTS[env]
        self.client = client or httpx.Client(timeout=15)
        self._token: str | None = None
        self._token_expires_at = 0.0

    # ---- auth + HTTP ------------------------------------------------------------------------
    def _access_token(self) -> str:
        if self._token and time.time() < self._token_expires_at - 30:
            return self._token
        try:
            resp = self.client.post(
                self.hosts["token"],
                data={
                    "client_id": self.client_id,
                    "client_version": self.client_version,
                    "client_secret": self.client_secret,
                    "grant_type": "client_credentials",
                },
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"phonepe auth unreachable: {exc}") from exc
        if resp.status_code >= 400:
            raise ProviderError(f"phonepe auth {resp.status_code}")
        body = resp.json()
        self._token = body["access_token"]
        self._token_expires_at = float(body.get("expires_at", time.time() + 300))
        return self._token

    def _post(self, path: str, payload: dict, merchant_account_id: str | None) -> dict:
        headers = {"Authorization": f"O-Bearer {self._access_token()}", "Content-Type": "application/json"}
        if merchant_account_id:  # partner integrations carry the end merchant's id
            headers["X-MERCHANT-ID"] = merchant_account_id
        try:
            resp = self.client.post(f"{self.hosts['api']}{path}", json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise unreachable("phonepe", exc) from exc
        try:
            body = resp.json() if resp.content else {}
        except ValueError:  # a proxy/gateway error page, not JSON
            body = {}
        if resp.status_code >= 400:
            raise (ProviderUnclear if resp.status_code >= 500 else ProviderError)(f"phonepe {resp.status_code}: {body.get('message') or body.get('code') or resp.text[:200]}")
        return body

    # ---- Adapter interface ------------------------------------------------------------------
    def create_payment(self, data: CreatePaymentInput) -> ProviderPayment:
        if data.amount_minor < MIN_AMOUNT_PAISE:
            raise ProviderError("phonepe minimum amount is 100 paise")
        mode = MODE_BY_METHOD.get(data.method)
        if not mode:
            raise ProviderError(f"phonepe does not support method {data.method}")
        body = self._post(
            "/payments/v2/pay",
            {
                "merchantOrderId": data.payment_id,  # letters, digits, _ and - only, max 63
                "amount": data.amount_minor,
                "paymentFlow": {"type": "PG", "paymentMode": {"type": mode}},
                "metaInfo": {"udf1": data.payment_id},
            },
            data.merchant_account_id,
        )
        action = {"type": "show_qr", "intent_url": body.get("intentUrl"), "qr_data": body.get("qrData")}
        return ProviderPayment(body["orderId"], None, action)

    def cancel(self, provider_ref: str, merchant_account_id: str | None, device_id: str | None = None) -> None:
        return None  # no cancel API; the order expires (see module docstring)

    def refund(self, data: RefundInput) -> ProviderRefund:
        if data.amount_minor < MIN_AMOUNT_PAISE:
            raise ProviderError("phonepe minimum refund is 100 paise")
        body = self._post(
            "/payments/v2/refund",
            {"merchantRefundId": data.refund_id, "originalMerchantOrderId": data.payment_id, "amount": data.amount_minor},
            data.merchant_account_id,
        )
        return ProviderRefund(body.get("refundId"), "pending")  # completion arrives by webhook

    def connection_token(self, merchant_account_id: str | None) -> str:
        raise ProviderError("phonepe has no terminal connection tokens")

    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> NormalizedEvent:
        self._verify_authorization(headers.get("authorization", ""))
        event = json.loads(body)
        name = event.get("event", "")
        p = event.get("payload") or {}

        if name in ("pg.order.completed", "pg.order.failed"):
            kind = "payment.captured" if name.endswith("completed") else "payment.declined"
            return NormalizedEvent(
                f"{name}:{p.get('orderId')}:{p.get('state')}", kind,
                payment_id=p.get("merchantOrderId"), provider_ref=p.get("orderId"),
                failure_reason=None if kind == "payment.captured" else (p.get("errorCode") or "payment failed"),
            )
        if name in ("pg.refund.completed", "pg.refund.failed"):
            kind = "refund.succeeded" if name.endswith("completed") else "refund.failed"
            return NormalizedEvent(
                f"{name}:{p.get('merchantRefundId')}:{p.get('state')}", kind,
                refund_id=p.get("merchantRefundId"), refund_provider_ref=p.get("refundId"),
            )
        return NormalizedEvent(f"{name}:unknown", "ignored")

    def _verify_authorization(self, header: str) -> None:
        if not (self.webhook_username and self.webhook_password):
            raise WebhookVerificationError("phonepe webhook credentials not configured")
        expected = hashlib.sha256(f"{self.webhook_username}:{self.webhook_password}".encode()).hexdigest()
        given = header.strip().removeprefix("SHA256 ").removeprefix("sha256 ").lower()
        if not hmac.compare_digest(expected, given):
            raise WebhookVerificationError("phonepe webhook authorization mismatch")
