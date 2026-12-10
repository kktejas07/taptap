"""Platform admin dashboard API: one view across every shop. Only emails listed in TAPPAY_ADMIN_EMAILS may use it,
signed in with the normal emailed code (an owner key). Reads are read-only; the only change is suspending a shop."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import Principal, require_principal
from .config import get_settings
from .db import get_db
from .errors import ApiError
from .models import Feedback, Merchant, Payment, User

router = APIRouter(prefix="/v1/admin")
PAID = ("captured", "partially_refunded", "refunded")


def is_admin_email(email: str | None) -> bool:
    allowed = {e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()}
    return bool(email) and email.lower() in allowed


def require_admin(p: Principal = Depends(require_principal), db: Session = Depends(get_db)) -> User:
    user = db.get(User, p.key.user_id) if p.is_owner and p.key.user_id else None
    if not user or user.deleted_at or not is_admin_email(user.email):
        raise ApiError(403, "forbidden", "This page is for Tap Tap administrators")
    return user


def _day_start(days_ago: int) -> datetime:
    d = datetime.now(timezone.utc).date() - timedelta(days=days_ago)
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


@router.get("/overview")
def overview(days: int = Query(14, ge=1, le=90), _: User = Depends(require_admin), db: Session = Depends(get_db)):
    since = _day_start(days - 1)
    shops = db.scalar(select(func.count()).select_from(Merchant).where(Merchant.status.is_distinct_from("closed"))) or 0
    suspended = db.scalar(select(func.count()).select_from(Merchant).where(Merchant.status == "suspended")) or 0
    review = db.scalar(select(func.count()).select_from(Payment).where(Payment.needs_review.is_(True))) or 0
    rows = db.execute(select(Payment.created_at, Payment.currency, Payment.amount_minor).where(
        Payment.created_at >= since, Payment.state.in_(PAID))).all()
    by_day: dict[tuple[str, str], list[int]] = {}
    for created, cur, amount in rows:
        k = (created.date().isoformat(), cur)
        by_day.setdefault(k, [0, 0])
        by_day[k][0] += 1
        by_day[k][1] += amount
    return {"shops": shops, "suspended": suspended, "needs_review": review,
            "avg_rating": db.scalar(select(func.avg(Feedback.rating))),
            "days": [{"date": d, "currency": c, "payments": v[0], "gross_minor": v[1]} for (d, c), v in sorted(by_day.items())]}


@router.get("/merchants")
def merchants(q: str = Query("", max_length=80), limit: int = Query(100, ge=1, le=500),
              _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Merchant).order_by(Merchant.created_at.desc()).limit(limit)
    if q.strip():
        stmt = stmt.where(Merchant.name.ilike(f"%{q.strip()}%"))
    shops = db.scalars(stmt).all()
    since = _day_start(29)
    vol = {mid: (n, total) for mid, n, total in db.execute(
        select(Payment.merchant_id, func.count(), func.coalesce(func.sum(Payment.amount_minor), 0))
        .where(Payment.created_at >= since, Payment.state.in_(PAID)).group_by(Payment.merchant_id))}
    return {"data": [{
        "id": m.id, "name": m.name, "country": m.country, "business_type": m.business_type, "status": m.status or "active",
        "payout": "upi" if m.bank_upi else ("bank" if m.bank_last4 else None), "payout_status": m.bank_status,
        "created_at": m.created_at.isoformat(), "last_30d_payments": vol.get(m.id, (0, 0))[0], "last_30d_gross_minor": vol.get(m.id, (0, 0))[1],
    } for m in shops]}


@router.get("/review")
def review_queue(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Payment, Merchant.name).join(Merchant, Merchant.id == Payment.merchant_id)
                      .where(Payment.needs_review.is_(True)).order_by(Payment.created_at.desc()).limit(100)).all()
    return {"data": [{"payment_id": p.id, "shop": name, "amount_minor": p.amount_minor, "currency": p.currency,
                      "state": p.state, "created_at": p.created_at.isoformat()} for p, name in rows]}


class StatusIn(BaseModel):
    status: str = Field(pattern="^(active|suspended)$")


@router.post("/merchants/{merchant_id}/status")
def set_status(merchant_id: str, body: StatusIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(Merchant, merchant_id)
    if not m or m.status == "closed":
        raise ApiError(404, "not_found", "Shop not found")
    m.status = None if body.status == "active" else "suspended"
    db.commit()
    return {"id": m.id, "status": m.status or "active"}
