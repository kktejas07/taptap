"""Push notifications through Expo's push service (https://docs.expo.dev/push-notifications/sending-notifications/).

Phones register an Expo push token; the API posts messages to Expo, which delivers them. Sending never blocks or
fails a payment: it runs in a background thread and errors are dropped. Written from Expo's documented API; not yet
run against the real service.
"""
from __future__ import annotations

import threading

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from . import states
from .auth import Principal, require_principal
from .config import get_settings
from .db import SessionLocal, get_db
from .errors import ApiError
from .models import ApiKey, Merchant, Payment, PushToken, User, utcnow

router = APIRouter(prefix="/v1")


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200, pattern=r"^(Expo|Exponent)PushToken\[[^\]]+\]$")
    platform: str | None = Field(default=None, pattern="^(android|ios|web)$")


@router.post("/push_token", status_code=201)
def register(body: TokenIn, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """Register this phone for notifications. A token belongs to one sign-in at a time; registering it again moves it."""
    row = db.scalar(select(PushToken).where(PushToken.token == body.token))
    if not row:
        row = PushToken(token=body.token, tenant_id=p.tenant.id)
        db.add(row)
    row.tenant_id, row.platform = p.tenant.id, body.platform
    row.user_id, row.key_id = p.key.user_id, p.key.id
    row.merchant_id = p.key.merchant_id if p.is_device else None
    db.commit()
    return {"registered": True}


@router.delete("/push_token")
def unregister(token: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    db.execute(delete(PushToken).where(PushToken.token == token, PushToken.tenant_id == p.tenant.id))
    db.commit()
    return {"registered": False}


def _post(messages: list[dict]) -> None:
    """Send to Expo and drop tokens it says are dead. Runs in a background thread."""
    s = get_settings()
    try:
        resp = httpx.post(s.push_url, json=messages, timeout=10, headers={"Accept": "application/json"})
        results = (resp.json() or {}).get("data") or []
    except Exception:
        return
    dead = [m["to"] for m, r in zip(messages, results)
            if isinstance(r, dict) and (r.get("details") or {}).get("error") == "DeviceNotRegistered"]
    if dead:
        with SessionLocal() as db:
            db.execute(delete(PushToken).where(PushToken.token.in_(dead)))
            db.commit()


def _send(tokens: list[str], title: str, body: str, data: dict | None = None) -> int:
    from . import gateway_settings  # superadmin push switch (Gateways screen), on top of the env switch

    if not tokens or not get_settings().push_enabled or not gateway_settings.effective()["push_alerts_enabled"]:
        return 0
    messages = [{"to": t, "title": title, "body": body, "sound": "default", "data": data or {}} for t in tokens]
    threading.Thread(target=_post, args=(messages,), daemon=True).start()
    return len(messages)


def money(amount_minor: int, currency: str) -> str:
    symbol = {"INR": "₹", "USD": "$", "AED": "AED "}.get(currency, currency + " ")
    return f"{symbol}{amount_minor / 100:,.2f}"


def _signed_in():
    """Only phones whose sign-in still works. Phones registered before sign-ins were noted (no key_id) are kept."""
    live = select(ApiKey.id).where(ApiKey.revoked.is_(False), or_(ApiKey.expires_at.is_(None), ApiKey.expires_at > utcnow()))
    return or_(PushToken.key_id.is_(None), PushToken.key_id.in_(live))


def _shop_tokens(db: Session, merchant: Merchant, pref: str) -> list[str]:
    """The owner's phones, unless they switched this kind of alert off, and the staff phones of this shop."""
    rows = db.execute(select(PushToken.token, User.notifications).outerjoin(User, User.id == PushToken.user_id).where(
        PushToken.tenant_id == merchant.tenant_id, _signed_in(),
        or_(PushToken.merchant_id.is_(None), PushToken.merchant_id == merchant.id)))
    return [token for token, prefs in rows if (prefs or {}).get(pref, True) is not False]


def payment_paid(db: Session, payment: Payment) -> int:
    return _send(_shop_tokens(db, payment.merchant, "paid"), f"{money(payment.amount_minor, payment.currency)} received",
                 "Payment collected with Tap Tap", {"payment_id": payment.id, "type": "paid"})


def payment_declined(db: Session, payment: Payment) -> int:
    return _send(_shop_tokens(db, payment.merchant, "declined"), "Payment not completed",
                 f"{money(payment.amount_minor, payment.currency)} was declined", {"payment_id": payment.id, "type": "declined"})


def payment_needs_review(db: Session, payment: Payment) -> int:
    amount = money(payment.amount_minor, payment.currency)
    late = payment.state in states.DEAD_STATES
    return _send(_shop_tokens(db, payment.merchant, "needs_review"), "Payment needs a check",
                 f"{amount} arrived after the bill closed. Please check in the app" if late
                 else f"The customer or their bank questioned a payment of {amount}. Please check in the app",
                 {"payment_id": payment.id, "type": "needs_review"})


def approval_requested(db: Session, payment: Payment) -> int:
    """Tell the customer a shop is waiting for them to approve."""
    if not payment.customer_user_id:
        return 0
    tokens = list(db.scalars(select(PushToken.token).where(PushToken.user_id == payment.customer_user_id, _signed_in())))
    return _send(tokens, f"{payment.merchant.name} is asking for {money(payment.amount_minor, payment.currency)}",
                 "Open Tap Tap to approve or decline", {"payment_id": payment.id, "type": "approval"})
