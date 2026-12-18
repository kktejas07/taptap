"""Platform admin dashboard API: one view across every shop. Only emails listed in TAPPAY_ADMIN_EMAILS may use it,
signed in with the normal emailed code (an owner key). Reads are read-only; the only change is suspending a shop."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .auth import Principal, require_principal
from .config import get_settings
from .db import get_db
from .errors import ApiError
from . import tap
from .models import AgentCase, Feedback, JoinCode, Merchant, Payment, User, utcnow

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
        "referral_code": m.referral_code,
        "payout": "upi" if m.bank_upi else ("bank" if m.bank_last4 else None), "payout_status": m.bank_status,
        "kyc_status": m.kyc_status, "id_review": m.id_review, "kyc_doc": m.kyc_doc, "kyc_last4": m.kyc_last4,
        "created_at": m.created_at.isoformat(), "last_30d_payments": vol.get(m.id, (0, 0))[0], "last_30d_gross_minor": vol.get(m.id, (0, 0))[1],
    } for m in shops]}


def _join_code_hash(code: str) -> str:
    # Same hash as accounts._code_hash("join", code); kept local to avoid a circular import.
    return hashlib.sha256(f"join:{code}".encode()).hexdigest()


@router.post("/merchants/{merchant_id}/join-code", status_code=201)
def merchant_join_code(merchant_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Issue the one-time 6-digit code a staff phone types to join this shop.

    The owner can make one in Settings → Staff phones; admins can do it here so test phones and new
    staff can be set up without logging in as the shop.
    """
    m = db.get(Merchant, merchant_id)
    if not m or m.status == "closed":
        raise ApiError(404, "not_found", "Shop not found")
    code = "".join(secrets.choice("0123456789") for _ in range(6))
    db.add(JoinCode(merchant_id=m.id, code_hash=_join_code_hash(code), expires_at=utcnow() + timedelta(minutes=10)))
    db.commit()
    return {"code": code, "expires_in_seconds": 600}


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


# ---- Gateways (Razorpay/Stripe keys from the superadmin screen) --------------------------------
# Values saved here are Fernet-encrypted in the database and win over environment variables; the API only
# ever returns masked previews and the source of each value. Without TAPPAY_SETTINGS_ENCRYPTION_KEY the
# screen is read-only and keys stay environment-only.

def _gateway_status() -> dict:
    from . import gateway_settings as gw

    eff = gw.effective()

    def src(key: str) -> str:
        return "settings" if eff[key + ":source"] == "settings" else ("environment" if eff[key] else "not set")

    s = get_settings()
    return {
        "encryption_ready": gw.encryption_ready(),
        "alerts": {
            "email_enabled": bool(eff["email_alerts_enabled"]),
            "email_configured": bool(s.postal_url and s.postal_api_key and s.postal_from),
            "sms_enabled": bool(eff["sms_alerts_enabled"]),
            "sms_configured": bool(s.sms_url and s.sms_api_key and s.sms_from),
            "whatsapp_enabled": bool(eff["whatsapp_alerts_enabled"]),
            "whatsapp_configured": bool(s.whatsapp_url and s.whatsapp_api_key and s.whatsapp_from),
            "push_enabled": bool(eff["push_alerts_enabled"] and s.push_enabled),
        },
        "razorpay": {
            "configured": bool(eff["razorpay_key_id"] and eff["razorpay_key_secret"] and eff["razorpay_webhook_secret"]),
            "key_id": eff["razorpay_key_id"],
            "key_id_preview": gw.preview(eff["razorpay_key_id"]), "key_id_source": src("razorpay_key_id"),
            "key_secret_set": bool(eff["razorpay_key_secret"]), "webhook_secret_set": bool(eff["razorpay_webhook_secret"]),
            "pos_enabled": bool(eff["razorpay_pos_enabled"]), "pos_device_set": bool(eff["razorpay_pos_device_id"]),
            "pos_device_id": eff["razorpay_pos_device_id"],
            "pos_store_set": bool(eff["razorpay_pos_store_id"]),
            "pos_store_id": eff["razorpay_pos_store_id"],
        },
        "stripe": {
            "configured": bool(eff["stripe_secret_key"] and eff["stripe_webhook_secret"]),
            "secret_preview": gw.preview(eff["stripe_secret_key"]), "secret_source": src("stripe_secret_key"),
            "webhook_secret_set": bool(eff["stripe_webhook_secret"]),
        },
    }


@router.get("/gateways")
def gateways(_: User = Depends(require_admin)):
    return _gateway_status()


class RazorpayIn(BaseModel):
    key_id: str | None = Field(default=None, pattern=r"^(rzp_(test|live)_[A-Za-z0-9]+)?$")
    key_secret: str | None = Field(default=None, max_length=200)
    webhook_secret: str | None = Field(default=None, max_length=200)
    pos_enabled: bool | None = None
    pos_device_id: str | None = Field(default=None, max_length=80)
    pos_store_id: str | None = Field(default=None, max_length=80)


class StripeIn(BaseModel):
    secret_key: str | None = Field(default=None, pattern=r"^(sk_(test|live)_[A-Za-z0-9]+)?$")
    webhook_secret: str | None = Field(default=None, max_length=200)


def _save_gateways(values: dict, admin: User, db: Session, names: tuple[str, ...]) -> dict:
    from . import gateway_settings as gw
    from .providers import registry

    if not gw.encryption_ready():
        raise ApiError(503, "settings_encryption_not_configured",
                       "Set TAPPAY_SETTINGS_ENCRYPTION_KEY on the server first (see README), or set these keys as environment variables")
    gw.save(db, values, admin.email)
    db.commit()
    for name in names:  # next payment rebuilds the adapter with the new keys
        registry._adapters.pop(name, None)
    return _gateway_status()


@router.put("/gateways/razorpay")
def save_razorpay(body: RazorpayIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Save Razorpay keys/POS settings. Empty strings clear the saved value (environment applies again).
    Omitted fields are left unchanged. Secrets are never echoed back."""
    names = {"key_id": "razorpay_key_id", "key_secret": "razorpay_key_secret", "webhook_secret": "razorpay_webhook_secret",
             "pos_enabled": "razorpay_pos_enabled", "pos_device_id": "razorpay_pos_device_id", "pos_store_id": "razorpay_pos_store_id"}
    values = {names[k]: v for k, v in body.model_dump(exclude_unset=True).items()}
    if "razorpay_pos_enabled" in values:  # an explicit off must win over a true environment value
        values["razorpay_pos_enabled"] = "true" if values["razorpay_pos_enabled"] else "false"
    return _save_gateways(values, admin, db, ("razorpay",))


@router.put("/gateways/stripe")
def save_stripe(body: StripeIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    names = {"secret_key": "stripe_secret_key", "webhook_secret": "stripe_webhook_secret"}
    values = {names[k]: v for k, v in body.model_dump(exclude_unset=True).items()}
    return _save_gateways(values, admin, db, ("stripe",))


class AlertsIn(BaseModel):
    email_enabled: bool | None = None
    sms_enabled: bool | None = None
    whatsapp_enabled: bool | None = None
    push_enabled: bool | None = None


@router.put("/gateways/alerts")
def save_alerts(body: AlertsIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Superadmin switches for payment-alert channels. Off stops that channel's payment alerts platform-wide
    (sign-in codes, receipts and daily summaries are unaffected). Takes effect on the next alert."""
    names = {"email_enabled": "email_alerts_enabled", "sms_enabled": "sms_alerts_enabled",
             "whatsapp_enabled": "whatsapp_alerts_enabled", "push_enabled": "push_alerts_enabled"}
    values = {names[k]: ("true" if v else "false") for k, v in body.model_dump(exclude_unset=True).items()}
    return _save_gateways(values, admin, db, ())


class RevealIn(BaseModel):
    field: str = Field(max_length=40)


_REVEAL_MAP: dict[str, dict[str, str]] = {
    "razorpay": {"key_secret": "razorpay_key_secret", "webhook_secret": "razorpay_webhook_secret"},
    "stripe": {"secret_key": "stripe_secret_key", "webhook_secret": "stripe_webhook_secret"},
}


@router.post("/gateways/{provider}/reveal")
def reveal_gateway_secret(provider: str, body: RevealIn, _: User = Depends(require_admin)):
    """Explicit superadmin-only reveal of one saved gateway secret. Never cached or returned on GET/PUT."""
    from fastapi.responses import JSONResponse

    from . import gateway_settings as gw

    mapping = _REVEAL_MAP.get(provider)
    if not mapping or body.field not in mapping:
        raise ApiError(404, "not_found", "Unknown gateway secret field")
    value = gw.effective()[mapping[body.field]]
    if not value:
        raise ApiError(404, "not_set", "That secret is not set")
    return JSONResponse({"value": value}, headers={"Cache-Control": "no-store"})


# ---- Tap, the audit agent ----------------------------------------------------------------------
@router.get("/tap/cases")
def tap_cases(status: str = Query("pending_human", pattern="^(pending_human|approved|rejected|superseded|all)$"),
              _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = (select(AgentCase, Merchant.name, User.email).outerjoin(Merchant, Merchant.id == AgentCase.merchant_id)
            .outerjoin(User, User.id == AgentCase.user_id).order_by(AgentCase.created_at.desc()).limit(100))
    if status != "all":
        stmt = stmt.where(AgentCase.status == status)
    return {"data": [tap.case_dict(c, name or (f"Customer {email}" if email else None)) for c, name, email in db.execute(stmt).all()]}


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
    done = tap.decide(db, case, admin, body.decision, body.note)
    if done.user_id:
        u = db.get(User, done.user_id)
        return tap.case_dict(done, f"Customer {u.email}" if u else None)
    return tap.case_dict(done, db.get(Merchant, done.merchant_id).name)
