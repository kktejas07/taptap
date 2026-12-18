"""Settling shops through Razorpay Route.

Money from a UPI payment lands in our Razorpay account. For each captured payment we move the shop's share (the
amount minus our fee) to the shop's *linked account*, and Razorpay settles that to the shop's bank account or UPI ID.
The linked account is created when the shop saves its payout details, because that is the only moment the full
account number exists on our side (we keep only the last 4 digits). Nothing here runs unless TAPPAY_RAZORPAY_ROUTE
is on. In mock mode the linked account is pretended, so the screens can be tried without Razorpay.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import alerts, states
from .config import get_settings
from .errors import ApiError
from .models import Merchant, Payment, User, new_id
from .providers import get_adapter
from .providers.base import ProviderError

log = logging.getLogger("tappay.settlement")
REGISTERED_TYPES = {"partnership", "llp", "private_limited", "public_limited", "trust", "society"}


def route_enabled(merchant: Merchant) -> bool:
    return get_settings().razorpay_route and merchant.country == "IN"


def _business_type(raw: str | None) -> str:
    key = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    return key if key in REGISTERED_TYPES else "individual"


def link_merchant(merchant: Merchant, owner: User | None, bank, pan: str | None = None) -> None:
    """Create the shop's linked account with its settlement destination. Sets the account id on `merchant`
    (the caller commits). Raises ApiError with Razorpay's reason when it is refused."""
    if get_settings().provider_mode == "mock":
        merchant.provider_account_id = merchant.provider_account_id or f"acc_mock_{new_id('x')[-10:]}"
        merchant.route_status = "activated"
        return
    btype = _business_type(merchant.business_type)
    if btype != "individual" and not pan:
        raise ApiError(422, "pan_required", "A registered business needs its PAN to set up payouts")
    if bank.upi_id:
        dest = {"method": "upi", "upi": {"vpa": bank.upi_id.strip().lower(), "beneficiary_name": bank.holder.strip(),
                                         "currency": "INR", "is_default": True}}
    else:
        dest = {"method": "bank_account", "bank_account": {"account_number": bank.account_number, "beneficiary_name": bank.holder.strip(),
                                                           "code_type": "ifsc", "code": bank.code.strip().upper(), "currency": "INR", "is_default": True}}
    body = {"type": "route", "tnc_accepted": True, "reference_id": merchant.id, "legal_business_name": merchant.name,
            "business_type": btype, "settlement_accounts": [dest], "notes": {"merchant_id": merchant.id}}
    if owner and owner.email:
        body["email"] = owner.email
    if pan and btype != "individual":
        body["legal_info"] = {"pan": pan.strip().upper()}
    try:
        res = get_adapter("razorpay").create_linked_account(body, idempotency_key=f"link-{merchant.id}-{abs(hash(str(dest))) % 10**8}")
    except ProviderError as exc:
        raise ApiError(422, "settlement_setup_failed", f"Razorpay could not set up payouts: {exc}") from exc
    merchant.provider_account_id = res.get("id")
    merchant.route_status = ((res.get("product_config") or {}).get("activation_status") or res.get("status") or "created")[:24]


def after_capture(db: Session, payment: Payment, fee_bps: int) -> None:
    """Move the shop's share to its linked account. Never raises: a failure is recorded and retried later."""
    m = payment.merchant
    if payment.provider != "razorpay" or not route_enabled(m) or payment.transfer_ref or not m.provider_account_id:
        return
    net = payment.amount_minor - payment.amount_minor * fee_bps // 10_000
    try:
        ref = get_adapter("razorpay").transfer(payment.provider_ref or "", m.provider_account_id, net,
                                                {"payment_id": payment.id}, idempotency_key=f"xfer-{payment.id}")
        payment.transfer_ref, payment.transfer_state = ref or "pending", "done"
    except Exception as exc:  # noqa: BLE001 - settlement must never undo a real payment
        payment.transfer_state = "failed"
        log.warning("transfer failed for %s: %s", payment.id, exc)
    db.commit()
    alerts.notify_settlement(db, payment, net,
                             "released" if payment.transfer_state == "done" else "settlement_failed")


def retry_pending(db: Session) -> int:
    """Try again every captured payment whose transfer failed. Returns how many now succeeded."""
    fee_bps = get_settings().platform_fee_bps
    done = 0
    for p in db.scalars(select(Payment).where(Payment.transfer_state == "failed", Payment.state.in_([states.CAPTURED, states.PARTIALLY_REFUNDED]))).all():
        p.transfer_state = None
        after_capture(db, p, fee_bps)
        done += p.transfer_state == "done"
    return done
