"""Pay with Tap Tap: a customer shows a short-lived code, the shop charges it, the customer approves.

Tap Tap never stores a card or holds a balance. The customer starts every payment by showing their code and
approves the exact amount on their own phone. In live mode the approval has to hand over to a payment provider
(a card saved with the provider, or UPI); that hop is not built, so this method only works in mock mode for now.
"""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import service, states
from .accounts import _code_hash, _digits, current_user, rate_limit
from .auth import Principal, require_principal
from .config import get_settings
from .db import get_db
from .errors import ApiError
from .models import Merchant, PayCode, Payment, User, as_utc, new_id, utcnow
from .providers.base import NormalizedEvent

router = APIRouter(prefix="/v1/wallet")
PAY_CODE_TTL = timedelta(minutes=2)
INVALID = "That Tap Tap code is wrong or has expired. Ask the customer to show a new one."


def resolve_pay_code(db: Session, request: Request, code: str, merchant: Merchant) -> tuple[PayCode, User]:
    """Find the customer behind a code the shop typed or scanned. The caller marks the code used."""
    rate_limit(request, "pay_code", 15, 60)  # 6 digits, 2 minutes: keep guessing slow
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
    return {"data": [_request_dict(db, r) for r in rows]}


@router.get("/history")
def wallet_history(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    rows = db.scalars(select(Payment).where(Payment.customer_user_id == user.id, Payment.method == "taptap",
                                            Payment.state != states.REQUIRES_ACTION)
                      .order_by(Payment.created_at.desc()).limit(30)).all()
    return {"data": [_request_dict(db, r) for r in rows]}


def _decide(db: Session, payment: Payment, kind: str, reason: str | None) -> dict:
    if payment.state != states.REQUIRES_ACTION:
        raise ApiError(409, "invalid_state", "This request is no longer waiting for you")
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
