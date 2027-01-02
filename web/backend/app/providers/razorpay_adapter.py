"""Razorpay adapter for UPI QR and POS card tap (India).

UPI QR flow: create a single-use, fixed-amount UPI QR code (POST /v1/payments/qr_codes, HTTP Basic auth with
key_id:key_secret). The customer pays by scanning it; Razorpay sends `qr_code.credited` to our webhook.
Refunds go to POST /v1/payments/{pay_id}/refund and need the Razorpay *payment* id, which we do not store, so
we look it up from the QR code (GET /v1/payments/qr_codes/{qr_id}/payments) at refund time, or from a POS
order (GET /v1/orders/{order_id}?expand[]=payments) for card tap.
Cancel closes the QR (POST /v1/payments/qr_codes/{qr_id}/close).

Card tap flow (Razorpay POS Unified APIs, Wireless Push): create an order (POST /v1/orders), push an
`initiate_checkout` device activity to the shop's POS device (POST /v1/devices/activity, authenticated with
the key id only), and the customer taps their card on that device — not on the phone running Tap Tap.
`payment.authorized` (card) or `payment.captured` (UPI) webhooks mark the payment paid; a failed attempt
is not final while the checkout is open, so it is ignored and the customer can retry on the device.
Cancelling closes the checkout (POST /v1/devices/activity with action `close_checkout`).
These shapes are verified from Razorpay's POS docs (Create an Order, Initiate/Close Checkout, Fetch an
Order With Payments, Payments webhooks); the wired gateway (localhost:8080) flow is not used.

Verified from Razorpay's docs: QR entity fields (type upi_qr, usage, fixed_amount, payment_amount in paise,
close_by, notes), the refund endpoint and body (amount, speed, notes, receipt; receipt acts as an idempotency
key; statuses pending/processed/failed), webhook signature = HMAC-SHA256 of the raw body with the webhook
secret in X-Razorpay-Signature, and event id in x-razorpay-event-id.
NOT verified (docs pages did not show them): the exact create/close/fetch-payments request and response
shapes and the webhook payload layouts below. They follow Razorpay's public API from memory, so run the first
test-mode payment before trusting them. Never run this with live keys until that passes in test mode.
UPI intent links are not offered by the QR API, so only `upi_qr` is supported.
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

API = "https://api.razorpay.com"
MIN_AMOUNT_PAISE = 100
QR_LIFETIME_SECONDS = 15 * 60  # Razorpay needs close_by to be at least 2 minutes ahead
REFUND_STATE = {"processed": "succeeded", "pending": "pending", "failed": "failed"}


class RazorpayAdapter:
    name = "razorpay"
    methods = frozenset({"upi_qr", "card_tap"})

    def __init__(self, key_id: str, key_secret: str, webhook_secret: str, api_base: str = API,
                 client: httpx.Client | None = None, route: bool = False,
                 pos_device_id: str = "", pos_store_id: str = ""):
        self.key_id, self.key_secret, self.webhook_secret = key_id, key_secret, webhook_secret
        self.route = route  # Route: collect on our account, then transfer; never act "as" the linked account
        self.pos_device_id, self.pos_store_id = pos_device_id, pos_store_id  # defaults; a merchant's own device wins
        self.api_base = api_base.rstrip("/")
        self.client = client or httpx.Client(timeout=15)

    @property
    def is_live_key(self) -> bool:
        return self.key_id.startswith("rzp_live_")

    # ---- HTTP -------------------------------------------------------------------------------
    def _request(self, method: str, path: str, merchant_account_id: str | None, payload: dict | None = None,
                 idempotency_key: str | None = None, params: dict | None = None, key_only: bool = False) -> dict:
        headers = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        if merchant_account_id and not self.route:  # Razorpay Route / partner: act on behalf of a linked account
            headers["X-Razorpay-Account"] = merchant_account_id
        # Device Activity (initiate/close checkout) authenticates with the key id and an empty password.
        auth = (self.key_id, "") if key_only else (self.key_id, self.key_secret)
        try:
            resp = self.client.request(method, f"{self.api_base}{path}", json=payload, params=params,
                                       auth=auth, headers=headers)
        except httpx.HTTPError as exc:
            raise unreachable("razorpay", exc, changes_something=method != "GET") from exc
        try:
            body = resp.json() if resp.content else {}
        except ValueError:  # a proxy/gateway error page, not JSON: report the status line below, not a 500
            body = {}
        if resp.status_code >= 400:
            err = (body.get("error") or {}) if isinstance(body, dict) else {}
            kind = ProviderUnclear if resp.status_code >= 500 and method != "GET" else ProviderError
            raise kind(f"razorpay {resp.status_code}: {err.get('description') or resp.text[:200]}")
        return body

    # ---- Adapter interface ------------------------------------------------------------------
    def create_payment(self, data: CreatePaymentInput) -> ProviderPayment:
        if data.method == "card_tap":
            return self._create_pos_payment(data)
        if data.method != "upi_qr":
            raise ProviderError(f"razorpay does not support method {data.method}")
        if data.currency.upper() != "INR":
            raise ProviderError("razorpay UPI supports INR only")
        if data.amount_minor < MIN_AMOUNT_PAISE:
            raise ProviderError("razorpay minimum amount is 100 paise")
        body = self._request("POST", "/v1/payments/qr_codes", data.merchant_account_id, {
            "type": "upi_qr",
            "name": "TapPay",
            "usage": "single_use",
            "fixed_amount": True,
            "payment_amount": data.amount_minor,
            "description": data.reference or data.payment_id,
            "close_by": int(time.time()) + QR_LIFETIME_SECONDS,
            "notes": {"payment_id": data.payment_id},
        })
        # image_content is the UPI string and only appears when Razorpay has enabled it for the account;
        # image_url is always there, so the app can show the image when there is no string to render.
        content = body.get("image_content")
        action = {"type": "show_qr", "intent_url": content, "qr_data": content, "image_url": body.get("image_url")}
        return ProviderPayment(body["id"], None, action)

    # ---- POS card tap (Wireless Push) ---------------------------------------------------------
    # The customer taps on the shop's Razorpay POS device, never on the phone running Tap Tap: this phone only
    # creates the payment here and shows a waiting screen while the device takes the card.
    def _create_pos_payment(self, data: CreatePaymentInput) -> ProviderPayment:
        if data.currency.upper() != "INR":
            raise ProviderError("razorpay POS supports INR only")
        if data.amount_minor < MIN_AMOUNT_PAISE:
            raise ProviderError("razorpay minimum amount is 100 paise")
        device_id = data.device_id or self.pos_device_id or None
        if not device_id:
            raise ProviderError("razorpay POS device is not configured for this shop")
        order = self._request("POST", "/v1/orders", None, {
            "amount": data.amount_minor,
            "currency": "INR",
            "receipt": data.payment_id[-40:],  # Razorpay caps receipt at 40 characters
            "notes": {"payment_id": data.payment_id},
        })
        order_id = order["id"]
        activity: dict = {
            "device_id": device_id,
            "action": "initiate_checkout",
            "notes": {"payment_id": data.payment_id},
            "initiate_checkout": {
                "name": data.merchant_name or "Tap Tap",
                "amount": data.amount_minor,
                "currency": "INR",
                "description": data.reference or data.payment_id,
                "type": "in_person",
                "order_id": order_id,
                "prefill": {"method": "card"},
            },
        }
        store_id = data.store_id or self.pos_store_id or None
        if store_id:  # optional for Wireless Push; sent when the account has one
            activity["store_id"] = store_id
        try:
            self._request("POST", "/v1/devices/activity", None, activity, key_only=True)
        except ProviderUnclear:
            # The machine may be showing this bill. Keep it open, so that it is watched and has to be cancelled (which
            # closes it on the machine) before the shop can ask for the money another way.
            pass
        action = {"type": "show_pos_tap", "sdk": "razorpay_pos", "order_id": order_id, "device_id": device_id}
        return ProviderPayment(order_id, None, action)

    def pos_payment_paid(self, order_id: str) -> str | None:
        """Poll a POS order (Razorpay's documented fallback to webhooks): paid once a card payment is
        authorized or a UPI payment is captured on it. Returns Razorpay's payment id, or None if unpaid."""
        body = self._request("GET", f"/v1/orders/{order_id}", None, params={"expand[]": "payments"})
        items = ((body.get("payments") or {}).get("items")) or []
        return next((i["id"] for i in items if i.get("status") in ("authorized", "captured")), None)

    def qr_payment_paid(self, qr_id: str, merchant_account_id: str | None = None) -> str | None:
        """Poll a UPI QR code (fallback when qr_code.credited is missed or delayed): paid once a payment is captured.
        Returns Razorpay's payment id, or None if unpaid."""
        body = self._request("GET", f"/v1/payments/qr_codes/{qr_id}/payments", merchant_account_id)
        return next((i["id"] for i in body.get("items") or [] if i.get("status") == "captured"), None)

    def _close_pos_checkout(self, device_id: str | None) -> None:
        if not device_id:
            raise ProviderError("razorpay POS device is not configured for this shop")
        self._request("POST", "/v1/devices/activity", None,
                      {"device_id": device_id, "action": "close_checkout"}, key_only=True)

    # ---- Route (linked accounts and transfers) -----------------------------------------------
    # Composite create (POST /v2/accounts with the settlement destination) is verified from Razorpay's docs:
    # type route, tnc_accepted, reference_id, legal_business_name (4-200 chars), business_type, one settlement
    # account (bank_account works in test and live, upi needs live keys and VPA settlements enabled), legal_info
    # optional for `individual`. NOT verified: the transfer and reverse_all shapes below (written from Razorpay's
    # public API); run one test-mode payment before trusting them.
    def create_linked_account(self, body: dict, idempotency_key: str) -> dict:
        return self._request("POST", "/v2/accounts", None, body, idempotency_key)

    def transfer(self, provider_ref: str, account_id: str, amount_minor: int, note: dict, idempotency_key: str) -> str:
        pay_id = self._razorpay_payment_id(provider_ref, None)
        body = self._request("POST", f"/v1/payments/{pay_id}/transfers", None, {"transfers": [{
            "account": account_id, "amount": amount_minor, "currency": "INR", "notes": note, "on_hold": False}]},
            idempotency_key)
        items = body.get("items") or []
        return (items[0] if items else body).get("id", "")

    def cancel(self, provider_ref: str, merchant_account_id: str | None, device_id: str | None = None) -> None:
        if provider_ref.startswith("order_"):  # POS checkout: Razorpay closes the latest open checkout on the device
            self._close_pos_checkout(device_id or self.pos_device_id or None)
        elif provider_ref:
            try:
                self._request("POST", f"/v1/payments/qr_codes/{provider_ref}/close", merchant_account_id)
            except ProviderError as exc:
                # QR auto-closes at 15 min before the 20-min sweeper; treat already-closed unpaid QRs as cancelled,
                # but never cancel if a captured payment actually landed on it.
                if "already closed" not in str(exc).lower():
                    raise
                if self.qr_payment_paid(provider_ref, merchant_account_id):
                    raise ProviderError("razorpay: QR code already paid") from exc

    def refund(self, data: RefundInput) -> ProviderRefund:
        if data.amount_minor < 1:
            raise ProviderError("invalid refund amount")
        pay_id = self._razorpay_payment_id(data.payment_provider_ref, data.merchant_account_id)
        body = self._request("POST", f"/v1/payments/{pay_id}/refund", data.merchant_account_id, {
            "amount": data.amount_minor,
            "speed": "normal",
            "receipt": data.refund_id,  # Razorpay treats a repeated receipt as a duplicate, so retries are safe
            "notes": {"refund_id": data.refund_id, "payment_id": data.payment_id},
            **({"reverse_all": 1} if self.route and data.merchant_account_id else {}),  # take it back from the shop's share
        })
        return ProviderRefund(body.get("id"), REFUND_STATE.get(body.get("status", "pending"), "pending"))

    def find_bill(self, pay_id: str) -> str | None:
        """The QR code or order a Razorpay payment (pay_...) belongs to, as we store it in provider_ref
        (https://razorpay.com/docs/api/qr-codes/fetch-payment-id)."""
        def ask(path: str, params: dict | None = None) -> dict:
            try:
                return self._request("GET", path, None, params=params)
            except ProviderError as exc:
                if str(exc).startswith("razorpay 400"):  # how Razorpay says "no such thing"
                    return {}
                raise
        codes = ask("/v1/payments/qr_codes", {"payment_id": pay_id}).get("items") or []
        return codes[0].get("id") if codes else ask(f"/v1/payments/{pay_id}").get("order_id")

    def find_refund(self, data: RefundInput) -> ProviderRefund | None:
        """Whether a refund we are unsure about exists at Razorpay
        (https://razorpay.com/docs/api/refunds/fetch-multiple-refund-payment). None = Razorpay never made it."""
        pay_id = self._razorpay_payment_id(data.payment_provider_ref, data.merchant_account_id)
        body = self._request("GET", f"/v1/payments/{pay_id}/refunds", data.merchant_account_id, params={"count": 100})
        for item in body.get("items") or []:
            notes = item.get("notes") if isinstance(item.get("notes"), dict) else {}
            if data.refund_id in (item.get("receipt"), notes.get("refund_id")):
                return ProviderRefund(item.get("id"), REFUND_STATE.get(item.get("status", "pending"), "pending"))
        return None

    def _razorpay_payment_id(self, provider_ref: str, merchant_account_id: str | None) -> str:
        if provider_ref.startswith("pay_"):
            return provider_ref
        if provider_ref.startswith("order_"):  # POS: the order holds the card payment (authorized until batch clearing)
            body = self._request("GET", f"/v1/orders/{provider_ref}", merchant_account_id,
                                 params={"expand[]": "payments"})
            items = ((body.get("payments") or {}).get("items")) or []
            for item in items:
                if item.get("status") in ("captured", "authorized"):
                    return item["id"]
            raise ProviderError("razorpay: no paid payment found for this POS order")
        body = self._request("GET", f"/v1/payments/qr_codes/{provider_ref}/payments", merchant_account_id)
        for item in body.get("items", []):
            if item.get("status") == "captured":
                return item["id"]
        raise ProviderError("razorpay: no captured payment found for this QR code")

    def connection_token(self, merchant_account_id: str | None) -> str:
        raise ProviderError("razorpay POS has no terminal connection tokens; the card is tapped on the POS device")

    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> NormalizedEvent:
        self._verify_signature(headers.get("x-razorpay-signature", ""), body)
        event = json.loads(body)
        name = event.get("event", "")
        event_id = headers.get("x-razorpay-event-id") or f"{name}:{event.get('created_at')}"
        payload = event.get("payload") or {}

        if name == "qr_code.credited":
            qr = (payload.get("qr_code") or {}).get("entity") or {}
            pay = (payload.get("payment") or {}).get("entity") or {}
            if pay.get("status") != "captured":
                return NormalizedEvent(event_id, "ignored")
            return NormalizedEvent(event_id, "payment.captured", payment_id=(qr.get("notes") or {}).get("payment_id"),
                                   provider_ref=qr.get("id"), provider_payment_ref=pay.get("id"))
        if name == "qr_code.closed":
            qr = (payload.get("qr_code") or {}).get("entity") or {}
            # A single-use QR also closes after being paid; never cancel a QR that received money.
            if (qr.get("payments_count_received") or 0) > 0 or (qr.get("payments_amount_received") or 0) > 0:
                return NormalizedEvent(event_id, "ignored")
            return NormalizedEvent(event_id, "payment.cancelled", payment_id=(qr.get("notes") or {}).get("payment_id"),
                                   provider_ref=qr.get("id"))
        if name in ("payment.authorized", "payment.captured", "payment.failed"):
            pay = (payload.get("payment") or {}).get("entity") or {}
            # POS payments carry the store (and, on the device, the device id); online checkout payments do not.
            is_pos = bool(pay.get("store_id") or pay.get("store") or pay.get("device_id"))
            notes = pay.get("notes") if isinstance(pay.get("notes"), dict) else {}
            payment_id = notes.get("payment_id")
            if name == "payment.failed":
                # Not final while the POS checkout is open: the customer can retry on the device.
                return NormalizedEvent(event_id, "ignored")
            if name == "payment.authorized" and not is_pos:
                return NormalizedEvent(event_id, "ignored")  # online checkout authorizes before capture; not used here
            if name == "payment.captured" and not (is_pos or payment_id):
                return NormalizedEvent(event_id, "ignored")
            if pay.get("status") == "failed":
                return NormalizedEvent(event_id, "ignored")
            # provider_ref is our stored POS order id (or QR id from qr_code.credited), so the service finds the
            # payment even though the webhook's payment notes do not carry our payment id.
            return NormalizedEvent(event_id, "payment.captured", payment_id=payment_id,
                                   provider_ref=pay.get("order_id"), provider_payment_ref=pay.get("id"))
        if name in ("refund.processed", "refund.failed"):
            ref = (payload.get("refund") or {}).get("entity") or {}
            kind = "refund.succeeded" if name == "refund.processed" else "refund.failed"
            notes = ref.get("notes") if isinstance(ref.get("notes"), dict) else {}
            return NormalizedEvent(event_id, kind, refund_id=notes.get("refund_id") or ref.get("receipt"), refund_provider_ref=ref.get("id"),
                                   provider_payment_ref=ref.get("payment_id"), amount_minor=ref.get("amount"))
        if name in ("transfer.processed", "transfer.failed"):
            trf = (payload.get("transfer") or {}).get("entity") or {}
            notes = trf.get("notes") if isinstance(trf.get("notes"), dict) else {}
            return NormalizedEvent(event_id, name, payment_id=notes.get("payment_id"),
                                   transfer_ref=trf.get("id"), failure_reason=trf.get("failure_reason"))
        if name in ("account.activated", "account.suspended", "account.rejected"):
            acc = (payload.get("account") or {}).get("entity") or {}
            status = acc.get("status") or name.split(".", 1)[1]
            return NormalizedEvent(event_id, "account.status", account_id=acc.get("id"), account_status=status)
        if name in ("payment.dispute.created", "payment.dispute.won", "payment.dispute.lost", "payment.dispute.closed"):
            disp = (payload.get("dispute") or {}).get("entity") or {}
            notes = disp.get("notes") if isinstance(disp.get("notes"), dict) else {}
            return NormalizedEvent(event_id, name, payment_id=notes.get("payment_id"),
                                   provider_ref=disp.get("payment_id"), dispute_id=disp.get("id"),
                                   failure_reason=disp.get("reason_code"))
        return NormalizedEvent(event_id, "ignored")

    def _verify_signature(self, signature: str, body: bytes) -> None:
        if not self.webhook_secret:
            raise WebhookVerificationError("razorpay webhook secret not configured")
        expected = hmac.new(self.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature.strip()):
            raise WebhookVerificationError("razorpay webhook signature mismatch")
