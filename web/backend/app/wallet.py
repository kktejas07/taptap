"""Pay with Tap Tap: a customer shows a short-lived code, the shop charges it, the customer approves.

Tap Tap never holds a balance and never sees a card number. The customer starts every payment by showing their
code and approves the exact amount on their own phone, paying with a card or UPI ID saved in their wallet. In live
mode saving a card and charging it has to go through a payment provider; that hop is not built, so saving
methods and approving only work in mock mode for now.
"""
from __future__ import annotations

import re
from datetime import timedelta

from pydantic import BaseModel, Field
from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import service, states
from .accounts import _code_hash, _digits, current_user
from .auth import Principal, require_principal
from .config import get_settings
from .db import get_db
from .errors import ApiError
from .models import Merchant, PayCode, Payment, SavedMethod, User, as_utc, new_id, utcnow
from .providers.base import NormalizedEvent
from .ratelimit import rate_limit, rate_limit_key

router = APIRouter(prefix="/v1/wallet")
PAY_CODE_TTL = timedelta(minutes=2)
INVALID = "That Tap Tap code is wrong or has expired. Ask the customer to show a new one."


def resolve_pay_code(db: Session, request: Request, code: str, merchant: Merchant) -> tuple[PayCode, User]:
    """Find the customer behind a code the shop typed or scanned. The caller marks the code used."""
    rate_limit(request, "pay_code", 15, 60)  # 6 digits, 2 minutes: keep guessing slow
    rate_limit_key(f"pay_code_shop:{merchant.id}", 30, 60)  # also when one shop guesses from many addresses
    row = db.scalar(select(PayCode).where(PayCode.code_hash == _code_hash("pay", code), PayCode.used.is_(False))
                    .order_by(PayCode.created_at.desc()).limit(1))
    if not row or as_utc(row.expires_at) < utcnow():
        raise ApiError(422, "invalid_pay_code", INVALID)
    user = db.get(User, row.user_id)
    if not user or user.deleted_at:
        raise ApiError(422, "invalid_pay_code", INVALID)
    if user.tenant_id == merchant.tenant_id:
        raise ApiError(422, "own_shop", "You cannot pay your own shop with your own Tap Tap code")
    return row, user


def _methods(db: Session, user: User) -> list[SavedMethod]:
    return list(db.scalars(select(SavedMethod).where(SavedMethod.user_id == user.id, SavedMethod.deleted_at.is_(None))
                           .order_by(SavedMethod.created_at)).all())


def _method_dict(m: SavedMethod) -> dict:
    return {"id": m.id, "kind": m.kind, "label": m.label, "last4": m.last4, "upi_id": m.upi_id}


def _request_dict(db: Session, p: Payment) -> dict:
    return {"payment_id": p.id, "shop": p.merchant.name, "amount_minor": p.amount_minor, "currency": p.currency,
            "state": p.state, "created_at": p.created_at.isoformat()}


def _mine(db: Session, user: User, payment_id: str) -> Payment:
    payment = db.get(Payment, payment_id)
    if not payment or payment.customer_user_id != user.id or payment.method != "taptap":
        raise ApiError(404, "not_found", "Request not found")
    return payment


@router.post("/code", status_code=201)
def new_pay_code(request: Request, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """A fresh code for the signed-in customer to show a shop. Older unused codes stop working."""
    user = current_user(db, p)
    rate_limit(request, "new_pay_code", 30, 60)
    for old in db.scalars(select(PayCode).where(PayCode.user_id == user.id, PayCode.used.is_(False))).all():
        old.used = True
    code = _digits(6)
    db.add(PayCode(user_id=user.id, code_hash=_code_hash("pay", code), expires_at=utcnow() + PAY_CODE_TTL))
    db.commit()
    return {"code": code, "expires_in_seconds": int(PAY_CODE_TTL.total_seconds())}


@router.get("/requests")
def pending_requests(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    rows = db.scalars(select(Payment).where(Payment.customer_user_id == user.id, Payment.method == "taptap",
                                            Payment.state == states.REQUIRES_ACTION).order_by(Payment.created_at.desc())).all()
    has = bool(_methods(db, user))
    return {"data": [{**_request_dict(db, r), "has_method": has} for r in rows]}


@router.get("/history")
def wallet_history(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    rows = db.scalars(select(Payment).where(Payment.customer_user_id == user.id, Payment.method == "taptap",
                                            Payment.state != states.REQUIRES_ACTION)
                      .order_by(Payment.created_at.desc()).limit(30)).all()
    return {"data": [_request_dict(db, r) for r in rows]}


class MethodIn(BaseModel):
    kind: str = Field(pattern="^(card|upi)$")
    label: str = Field(default="", max_length=40)  # for a card: its brand, for example Visa
    last4: str | None = None
    upi_id: str | None = Field(default=None, max_length=100)


@router.get("/methods")
def list_methods(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return {"data": [_method_dict(m) for m in _methods(db, current_user(db, p))]}


@router.post("/methods", status_code=201)
def add_method(body: MethodIn, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    if get_settings().provider_mode != "mock":
        # A real card has to be saved with the provider (Stripe or Razorpay) so Tap Tap never touches it. Not built yet.
        raise ApiError(501, "not_available", "Saving a card or UPI ID is not available yet")
    if len(_methods(db, user)) >= 5:
        raise ApiError(422, "too_many_methods", "You can keep up to 5 cards or UPI IDs. Remove one first.")
    if body.kind == "card":
        if not body.last4 or not re.fullmatch(r"\d{4}", body.last4):
            raise ApiError(422, "invalid_card", "Enter only the last 4 digits of the card. Never send the full number.")
        m = SavedMethod(user_id=user.id, kind="card", label=(body.label.strip() or "Card"), last4=body.last4)
    else:
        vpa = (body.upi_id or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9._-]{2,64}@[a-z][a-z0-9]{1,30}", vpa):
            raise ApiError(422, "invalid_upi", "That does not look like a UPI ID, for example name@bank")
        m = SavedMethod(user_id=user.id, kind="upi", label="UPI", upi_id=vpa)
    db.add(m); db.commit()
    return _method_dict(m)


@router.delete("/methods/{method_id}")
def remove_method(method_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    m = db.get(SavedMethod, method_id)
    if not m or m.user_id != user.id or m.deleted_at:
        raise ApiError(404, "not_found", "Not found")
    m.deleted_at = utcnow(); db.commit()
    return {"ok": True}


def _decide(db: Session, payment: Payment, kind: str, reason: str | None) -> dict:
    if payment.state != states.REQUIRES_ACTION:
        raise ApiError(409, "invalid_state", "This request is no longer waiting for you")
    if kind == "payment.captured" and not _methods(db, db.get(User, payment.customer_user_id)):
        raise ApiError(409, "no_funding_method", "Add a card or UPI ID to your Tap Tap wallet first, then approve")
    if get_settings().provider_mode != "mock":
        # Live approval must charge the customer's own payment method through a provider. Not built yet.
        raise ApiError(501, "not_available", "Paying with Tap Tap is not available yet")
    service.apply_event(db, payment.provider, NormalizedEvent(new_id("wal"), kind, payment_id=payment.id, failure_reason=reason))
    db.refresh(payment)
    return _request_dict(db, payment)


@router.post("/requests/{payment_id}/approve")
def approve(payment_id: str, background: BackgroundTasks, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    return _decide(db, _mine(db, user, payment_id), "payment.captured", None)


@router.post("/requests/{payment_id}/decline")
def decline(payment_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    return _decide(db, _mine(db, user, payment_id), "payment.declined", "The customer declined the request")
