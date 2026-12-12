"""Platform admin dashboard API: one view across every shop. Only emails listed in TAPPAY_ADMIN_EMAILS may use it,
signed in with the normal emailed code (an owner key). Reads are read-only; the only change is suspending a shop."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .auth import Principal, require_principal
from .config import get_settings
from .db import get_db
from .errors import ApiError
from . import tap
from .models import AdminTask, AgentCase, Feedback, Merchant, Payment, User, utcnow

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
        "kyc_status": m.kyc_status, "id_review": m.id_review, "kyc_doc": m.kyc_doc, "kyc_last4": m.kyc_last4,
        "created_at": m.created_at.isoformat(), "last_30d_payments": vol.get(m.id, (0, 0))[0], "last_30d_gross_minor": vol.get(m.id, (0, 0))[1],
    } for m in shops]}


def _kyc_state(m: Merchant) -> str:
    if m.id_review == "reviewed":
        return "reviewed"
    if m.id_review == "rejected":
        return "rejected"
    return "pending"


@router.get("/kyc")
def kyc_queue(state: str = Query("all", pattern="^(all|pending|reviewed|rejected)$"),
              _: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Shops and their ID check. The photo itself is never stored: only the result, the document type
    and the last four characters. Reviewing a document happens through a Tap case."""
    shops = db.scalars(select(Merchant).where(Merchant.status.is_distinct_from("closed"))
                       .order_by(Merchant.created_at.desc()).limit(500)).all()
    counts = {"pending": 0, "reviewed": 0, "rejected": 0}
    for m in shops:
        counts[_kyc_state(m)] += 1
    if state != "all":
        shops = [m for m in shops if _kyc_state(m) == state]
    return {"counts": counts, "data": [{
        "id": m.id, "name": m.name, "country": m.country, "business_type": m.business_type,
        "status": m.status or "active", "kyc_status": m.kyc_status, "id_review": m.id_review,
        "kyc_doc": m.kyc_doc, "kyc_last4": m.kyc_last4, "payout_status": m.bank_status,
        "created_at": m.created_at.isoformat(),
    } for m in shops]}


@router.get("/payments")
def all_payments(q: str = Query("", max_length=80), state: str = Query("all", max_length=24),
                 limit: int = Query(100, ge=1, le=500), _: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    stmt = select(Payment, Merchant.name).join(Merchant, Merchant.id == Payment.merchant_id)
    if state == "needs_review":
        stmt = stmt.where(Payment.needs_review.is_(True))
    elif state != "all":
        stmt = stmt.where(Payment.state == state)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Payment.id.ilike(like), Payment.reference.ilike(like), Merchant.name.ilike(like)))
    rows = db.execute(stmt.order_by(Payment.created_at.desc()).limit(limit)).all()
    return {"data": [{
        "payment_id": p.id, "merchant_id": p.merchant_id, "shop": name, "amount_minor": p.amount_minor,
        "currency": p.currency, "method": p.method, "state": p.state, "refunded_minor": p.refunded_minor,
        "needs_review": p.needs_review, "created_at": p.created_at.isoformat(),
    } for p, name in rows]}


# ---- Internal admin tasks ----------------------------------------------------------------------
def _task_due(value: str | None) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ApiError(422, "invalid_due_date", "Use a date like 2026-12-31") from exc


def _task_dict(t: AdminTask, shop: str | None) -> dict:
    return {"id": t.id, "title": t.title, "notes": t.notes,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "status": t.status, "merchant_id": t.merchant_id, "shop": shop,
            "created_at": t.created_at.isoformat(),
            "completed_at": t.completed_at.isoformat() if t.completed_at else None}


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    merchant_id: str | None = Field(default=None, max_length=40)


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    notes: str | None = Field(default=None, max_length=1000)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    status: str | None = Field(default=None, pattern="^(open|done)$")
    merchant_id: str | None = Field(default=None, max_length=40)


def _task_rows(db: Session, status: str) -> list[dict]:
    stmt = select(AdminTask, Merchant.name).outerjoin(Merchant, Merchant.id == AdminTask.merchant_id)
    if status != "all":
        stmt = stmt.where(AdminTask.status == status)
    rows = db.execute(stmt.order_by(AdminTask.status.desc(), AdminTask.due_date.is_(None),
                                    AdminTask.due_date, AdminTask.created_at.desc()).limit(300)).all()
    return [_task_dict(t, shop) for t, shop in rows]


@router.get("/tasks")
def tasks(status: str = Query("all", pattern="^(all|open|done)$"), _: User = Depends(require_admin),
          db: Session = Depends(get_db)):
    counts = {s: db.scalar(select(func.count()).select_from(AdminTask).where(AdminTask.status == s)) or 0
              for s in ("open", "done")}
    return {"counts": counts, "data": _task_rows(db, status)}


@router.post("/tasks", status_code=201)
def task_create(body: TaskIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.merchant_id and not db.get(Merchant, body.merchant_id):
        raise ApiError(404, "not_found", "Shop not found")
    t = AdminTask(title=body.title.strip(), notes=(body.notes or "").strip() or None,
                  due_date=_task_due(body.due_date), merchant_id=body.merchant_id, created_by=admin.id)
    db.add(t)
    db.commit()
    shop = db.get(Merchant, t.merchant_id).name if t.merchant_id else None
    return _task_dict(t, shop)


@router.patch("/tasks/{task_id}")
def task_update(task_id: str, body: TaskPatch, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(AdminTask, task_id)
    if not t:
        raise ApiError(404, "not_found", "Task not found")
    if body.title is not None:
        t.title = body.title.strip()
    if body.notes is not None:
        t.notes = body.notes.strip() or None
    if body.due_date is not None:
        t.due_date = _task_due(body.due_date)
    if body.merchant_id is not None:
        if body.merchant_id and not db.get(Merchant, body.merchant_id):
            raise ApiError(404, "not_found", "Shop not found")
        t.merchant_id = body.merchant_id or None
    if body.status is not None and body.status != t.status:
        t.status = body.status
        t.completed_at = utcnow() if body.status == "done" else None
    db.commit()
    shop = db.get(Merchant, t.merchant_id).name if t.merchant_id else None
    return _task_dict(t, shop)


@router.delete("/tasks/{task_id}")
def task_delete(task_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    t = db.get(AdminTask, task_id)
    if not t:
        raise ApiError(404, "not_found", "Task not found")
    db.delete(t)
    db.commit()
    return {"deleted": True}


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


# ---- Tap, the audit agent ----------------------------------------------------------------------
@router.get("/tap/cases")
def tap_cases(status: str = Query("pending_human", pattern="^(pending_human|approved|rejected|superseded|all)$"),
              _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(AgentCase, Merchant.name).join(Merchant, Merchant.id == AgentCase.merchant_id).order_by(AgentCase.created_at.desc()).limit(100)
    if status != "all":
        stmt = stmt.where(AgentCase.status == status)
    return {"data": [tap.case_dict(c, name) for c, name in db.execute(stmt).all()]}


@router.post("/tap/run")
def tap_run(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Ask Tap to look at every shop now. It only opens cases; nothing about a shop changes until a person decides."""
    return tap.run_audit(db)


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(default=None, max_length=300)


@router.post("/tap/cases/{case_id}/decide")
def tap_decide(case_id: str, body: DecisionIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    case = db.get(AgentCase, case_id)
    if not case:
        raise ApiError(404, "not_found", "Case not found")
    name = db.get(Merchant, case.merchant_id).name
    return tap.case_dict(tap.decide(db, case, admin, body.decision, body.note), name)
