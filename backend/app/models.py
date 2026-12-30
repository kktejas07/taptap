from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:24]}"


class Base(DeclarativeBase):
    pass


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ten"))
    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(20), default="merchant")  # merchant | platform | internal
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("key"))
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    scope: Mapped[str] = mapped_column(String(20), default="secret")  # secret | device
    mode: Mapped[str] = mapped_column(String(10), default="test")  # test | live
    merchant_id: Mapped[str | None] = mapped_column(ForeignKey("merchants.id"), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)  # e.g. the staff member's name
    user_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)  # owner sessions
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    """A shop owner who signs in with a code sent to their email. One user owns one tenant."""
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("usr"))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    pin_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)  # owner PIN, asked before refunds
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)  # E.164, set once verified
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    id_review: Mapped[str | None] = mapped_column(String(12), nullable=True)  # customer ID check: reviewed | rejected
    face_review: Mapped[str | None] = mapped_column(String(12), nullable=True)  # face check: reviewed | rejected
    kyc_doc: Mapped[str | None] = mapped_column(String(12), nullable=True)
    kyc_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    notifications: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LoginCode(Base):
    __tablename__ = "login_codes"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("lc"))
    email: Mapped[str] = mapped_column(String(254), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JoinCode(Base):
    """One-time code an owner shows so a staff phone can join the shop."""
    __tablename__ = "join_codes"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("jc"))
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PayCode(Base):
    """Short-lived code a customer shows a shop to be charged with Tap Tap. Single use."""
    __tablename__ = "pay_codes"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pc"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedMethod(Base):
    """A way a customer pays from their Tap Tap wallet: a card or a UPI ID. Only a label and the last 4 digits
    (or the UPI ID) are kept here. The card itself is never seen or stored by Tap Tap; in live mode it is saved
    with the payment provider and only that provider's reference lives here."""
    __tablename__ = "saved_methods"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("sm"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # card | upi
    label: Mapped[str] = mapped_column(String(60))
    last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    upi_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Merchant(Base):
    __tablename__ = "merchants"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("mer"))
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2))
    provider_account_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    route_status: Mapped[str | None] = mapped_column(String(24), nullable=True)  # Razorpay Route linked account: created | activated | ...
    # Stripe Terminal location (tml_...) the phone reads cards under; create it in the Stripe dashboard
    terminal_location_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Razorpay POS device (and store) card taps are pushed to in India; issued by the Razorpay POS Integrations team
    pos_device_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pos_store_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    kyc_status: Mapped[str] = mapped_column(String(20), default="pending")
    # Shared with other shop owners; a new merchant created with it is recorded as referred by this one
    referral_code: Mapped[str] = mapped_column(String(12), unique=True, default=lambda: "TAP" + uuid.uuid4().hex[:7].upper())
    referred_by_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    business_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Payout bank account. Only the holder, IFSC/routing code and last 4 digits are kept; the full number is
    # never stored here. Real verification and payouts go through the payment provider's onboarding.
    bank_holder: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    bank_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Payout by UPI ID instead of a bank account (the simplest set-up for a driver or small shop).
    bank_upi: Mapped[str | None] = mapped_column(String(80), nullable=True)
    bank_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # submitted | verified | rejected
    # Identity document review by a person (the image itself is never stored). reviewed | rejected
    id_review: Mapped[str | None] = mapped_column(String(20), nullable=True)
    kyc_doc: Mapped[str | None] = mapped_column(String(12), nullable=True)
    kyc_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    staff_charge_limit_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # GST rate in basis points (1800 = 18%) the shop's prices include. None = the shop does not issue GST invoices.
    gst_rate_bps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # None/active | suspended | closed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlatformSetting(Base):
    """One superadmin-saved setting (gateway keys from the Gateways screen). Values are Fernet-encrypted
    at rest and never returned by the API; absence of a row means the server environment value applies."""

    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("merchant_id", "idempotency_key", name="uq_payment_idem"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pay"))
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    method: Mapped[str] = mapped_column(String(20))  # card_tap | upi_qr | upi_intent
    state: Mapped[str] = mapped_column(String(24), default="created", index=True)
    provider: Mapped[str] = mapped_column(String(20), default="")
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    # The provider's own payment id (Razorpay pay_...), learned when it is paid. provider_ref is the QR code or order.
    provider_payment_ref: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    client_token: Mapped[str | None] = mapped_column(String(300), nullable=True)
    transfer_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)  # Route transfer to the shop's linked account
    transfer_state: Mapped[str | None] = mapped_column(String(12), nullable=True)  # done | failed
    next_action: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(80))
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    refunded_minor: Mapped[int] = mapped_column(Integer, default=0)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    # Unguessable token for the public receipt page (/r/<token>); never the payment id
    # Set for "taptap" payments: the customer who showed their code and must approve the request
    customer_user_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    receipt_token: Mapped[str] = mapped_column(String(40), unique=True, default=lambda: uuid.uuid4().hex)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    merchant: Mapped[Merchant] = relationship()
    refunds: Mapped[list[Refund]] = relationship(back_populates="payment")


class Feedback(Base):
    """One customer rating per payment, entered on the merchant's phone after a sale."""
    __tablename__ = "feedback"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("fb"))
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id"), unique=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(String(280), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (Index("uq_refund_idem", "payment_id", "idempotency_key", unique=True),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ref"))
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id"), index=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state: Mapped[str] = mapped_column(String(12), default="pending")  # pending | succeeded | failed
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    payment: Mapped[Payment] = relationship(back_populates="refunds")


class PaymentEvent(Base):
    """Append-only history of everything that happened to a payment."""

    __tablename__ = "payment_events"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pev"))
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProviderEvent(Base):
    """De-duplication of inbound provider webhooks."""

    __tablename__ = "provider_events"
    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_provider_event"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pre"))
    provider: Mapped[str] = mapped_column(String(20))
    event_id: Mapped[str] = mapped_column(String(160))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("led"))
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id"), index=True)
    refund_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    account: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(6))  # debit | credit
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("whe"))
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    secret: Mapped[str] = mapped_column(String(80))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("whd"))
    endpoint_id: Mapped[str] = mapped_column(ForeignKey("webhook_endpoints.id"), index=True)
    event_id: Mapped[str] = mapped_column(String(40))
    event_type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)  # pending | delivered | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PushToken(Base):
    """A phone that can be sent push notifications (Expo push token). One row per token."""
    __tablename__ = "push_tokens"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pt"))
    token: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)  # set for signed-in people
    merchant_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)  # set for staff phones
    platform: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # The sign-in that registered this phone. Once it is signed out, removed or expired, alerts stop.
    key_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DailySummarySent(Base):
    """Marks that a shop's summary for one UTC day has been handled, so it is never emailed twice."""
    __tablename__ = "daily_summaries_sent"
    __table_args__ = (UniqueConstraint("merchant_id", "day", name="uq_summary_day"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ds"))
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    day: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD, UTC
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PhoneCode(Base):
    """A one-time code sent by SMS to prove the owner holds a phone number. Only a hash is kept."""
    __tablename__ = "phone_codes"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pcd"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    phone: Mapped[str] = mapped_column(String(20))
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentCase(Base):
    """One thing the Tap agent looked at and what it recommends. The agent never acts by itself: a person in the
    admin dashboard approves or rejects, and only then does anything change."""
    __tablename__ = "agent_cases"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("case"))
    kind: Mapped[str] = mapped_column(String(20))  # payout_verify | shop_audit | document_check
    merchant_id: Mapped[str | None] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)  # customer ID checks
    status: Mapped[str] = mapped_column(String(20), default="pending_human", index=True)  # pending_human | approved | rejected | superseded
    risk: Mapped[str] = mapped_column(String(10))  # low | medium | high
    recommendation: Mapped[str] = mapped_column(String(10))  # approve | reject | escalate
    decider: Mapped[str] = mapped_column(String(20), default="rules")  # rules | rules+model
    reasons: Mapped[list | None] = mapped_column(JSON, nullable=True)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    history: Mapped[list | None] = mapped_column(JSON, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
