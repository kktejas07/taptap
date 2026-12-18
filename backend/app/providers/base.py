from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Protocol


class ProviderError(Exception):
    """The provider rejected a call or could not be reached."""


class WebhookVerificationError(Exception):
    """An inbound webhook failed signature or authorization checks."""


@dataclass
class CreatePaymentInput:
    payment_id: str
    merchant_account_id: str | None
    amount_minor: int
    currency: str
    method: str
    reference: str | None = None
    # Card-tap terminal to push the payment to (Razorpay POS device / store). None = the adapter's own default.
    device_id: str | None = None
    store_id: str | None = None
    merchant_name: str | None = None


@dataclass
class ProviderPayment:
    provider_ref: str
    client_token: str | None = None
    # What the client must do next, e.g. {"type": "collect_tap"} or {"type": "show_qr", "intent_url": "..."}
    next_action: dict = field(default_factory=dict)


@dataclass
class RefundInput:
    refund_id: str
    payment_id: str
    payment_provider_ref: str
    merchant_account_id: str | None
    amount_minor: int
    currency: str


@dataclass
class ProviderRefund:
    provider_ref: str | None
    state: str  # succeeded | pending | failed


@dataclass
class NormalizedEvent:
    event_id: str
    # payment.captured | payment.declined | payment.cancelled | refund.succeeded | refund.failed |
    # transfer.processed | transfer.failed | account.status | payment.dispute.* | ignored
    kind: str
    payment_id: str | None = None
    provider_ref: str | None = None
    refund_id: str | None = None
    refund_provider_ref: str | None = None
    failure_reason: str | None = None
    transfer_ref: str | None = None
    account_id: str | None = None
    account_status: str | None = None
    dispute_id: str | None = None


class ProviderAdapter(Protocol):
    name: str
    methods: frozenset[str]

    def create_payment(self, data: CreatePaymentInput) -> ProviderPayment: ...

    def cancel(self, provider_ref: str, merchant_account_id: str | None, device_id: str | None = None) -> None: ...

    def refund(self, data: RefundInput) -> ProviderRefund: ...

    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> NormalizedEvent: ...

    def connection_token(self, merchant_account_id: str | None) -> str: ...
