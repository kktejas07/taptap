from typing import Annotated
from pydantic import BaseModel, Field

from .models import Merchant, Payment, Refund


MAX_AMOUNT = 2**31 - 1  # what the database column holds


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: str = Field(default="merchant", pattern="^(merchant|platform|internal)$")


class MerchantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    country: str = Field(min_length=2, max_length=2)
    provider_account_id: str | None = None
    terminal_location_id: str | None = None
    pos_device_id: str | None = None
    pos_store_id: str | None = None
    referral_code: str | None = Field(default=None, max_length=12)
    business_type: str | None = Field(default=None, max_length=60)
    address: str | None = Field(default=None, max_length=300)
    tax_id: str | None = Field(default=None, max_length=40)


class PaymentCreate(BaseModel):
    merchant_id: str
    amount_minor: int = Field(gt=0, le=MAX_AMOUNT, description="Integer minor units, e.g. paise or cents")
    currency: str = Field(min_length=3, max_length=3)
    method: str = Field(default="card_tap", pattern="^(card_tap|upi_qr|upi_intent|taptap)$")
    reference: str | None = Field(default=None, max_length=120)
    pay_code: str | None = Field(default=None, pattern=r"^\d{6}$", description="The customer's Tap Tap code, for method taptap")


class RefundCreate(BaseModel):
    payment_id: str
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_AMOUNT, description="Omit for the full remaining amount")
    reason: str | None = Field(default=None, max_length=200)
    pin: str | None = Field(default=None, max_length=6, description="Owner PIN, required for a signed-in owner who has set one")


class FeedbackCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    tags: list[Annotated[str, Field(max_length=30)]] = Field(default_factory=list, max_length=6)
    note: str | None = Field(default=None, max_length=280)


class ReceiptEmail(BaseModel):
    to: str = Field(min_length=5, max_length=254)


class WebhookEndpointCreate(BaseModel):
    url: str = Field(pattern="^https?://", max_length=500)


class SimulateRequest(BaseModel):
    outcome: str = Field(pattern="^(captured|declined|cancelled)$")


def merchant_dict(m: Merchant) -> dict:
    return {"id": m.id, "object": "merchant", "name": m.name, "country": m.country, "kyc_status": m.kyc_status,
            "provider_account_id": m.provider_account_id, "route_status": m.route_status, "terminal_location_id": m.terminal_location_id,
            "pos_device_id": m.pos_device_id, "pos_store_id": m.pos_store_id, "referral_code": m.referral_code,
            "business_type": m.business_type, "address": m.address, "tax_id": m.tax_id,
            "bank": {"holder": m.bank_holder, "last4": m.bank_last4, "code": m.bank_code, "upi_id": m.bank_upi, "status": m.bank_status} if (m.bank_last4 or m.bank_upi) else None,
            "staff_charge_limit_minor": m.staff_charge_limit_minor, "gst_rate_bps": m.gst_rate_bps, "status": m.status or "active",
            "id_review": m.id_review, "id_doc": m.kyc_doc}


def payment_dict(p: Payment) -> dict:
    return {
        "id": p.id, "object": "payment", "merchant_id": p.merchant_id, "amount_minor": p.amount_minor,
        "currency": p.currency, "method": p.method, "state": p.state, "provider": p.provider,
        "reference": p.reference, "next_action": p.next_action, "client_token": p.client_token,
        "failure_reason": p.failure_reason, "refunded_minor": p.refunded_minor,
        "needs_review": p.needs_review, "created_at": p.created_at.isoformat(),
    }


def refund_dict(r: Refund) -> dict:
    return {"id": r.id, "object": "refund", "payment_id": r.payment_id, "amount_minor": r.amount_minor,
            "reason": r.reason, "state": r.state, "created_at": r.created_at.isoformat()}
