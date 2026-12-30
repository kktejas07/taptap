"""Owner accounts, staff phones and shop profile.

Sign-in is passwordless: a 6-digit code is emailed (Postal) and exchanged for an owner session key.
Staff phones join with a one-time code the owner shows them and get a device key (no refunds, one merchant).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, time as dtime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import admin, email_templates, facecheck, kyc, limits, mailer, phone as phonefmt, service, tap, tax
from .auth import Principal, issue_key, merchant_for, require_principal, require_secret
from .config import get_settings
from .db import get_db
from .errors import ApiError
from .models import ApiKey, JoinCode, LoginCode, Merchant, PhoneCode, Tenant, User, as_utc, utcnow
from . import settlement
from .ratelimit import pin_guard, rate_limit
from .schemas import merchant_dict

router = APIRouter(prefix="/v1")

CODE_TTL = timedelta(minutes=10)
OWNER_SESSION_TTL = timedelta(days=30)
STAFF_DEVICE_TTL = timedelta(days=30)
MAX_CODE_ATTEMPTS = 5
MAX_CODES_PER_HOUR = 5


def _digits(n: int) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(n))


def _code_hash(scope: str, code: str) -> str:
    return hashlib.sha256(f"{scope}:{code}".encode()).hexdigest()


def _pin_hash(pin: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 120_000).hex()


def pin_matches(stored: str, pin: str) -> bool:
    salt = stored.split("$", 1)[0]
    return hmac.compare_digest(stored, _pin_hash(pin, salt))


def check_pin(user: User, pin: str | None, message: str) -> None:
    if not pin:  # nothing was guessed, so it does not count as a try
        raise ApiError(403, "wrong_pin", message)
    with pin_guard(user.id):
        if not pin_matches(user.pin_hash, pin):
            raise ApiError(403, "wrong_pin", message)


def current_user(db: Session, p: Principal) -> User:
    user = db.get(User, p.key.user_id) if p.key.user_id else None
    if not p.is_owner or not user or user.deleted_at:
        raise ApiError(403, "forbidden", "Sign in as the shop owner to do this")
    return user


def user_dict(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "has_pin": bool(u.pin_hash),
            "phone_verified": bool(u.phone_verified_at), "phone_masked": (u.phone[:3] + "•••••" + u.phone[-2:]) if u.phone_verified_at and u.phone else None,
            "id_review": u.id_review, "id_doc": u.kyc_doc, "face_review": u.face_review,
            "notifications": u.notifications or DEFAULT_NOTIFICATIONS}


DEFAULT_NOTIFICATIONS = {"payment_sound": True, "paid": True, "declined": True, "needs_review": True,
                         "refunds": True, "daily_summary": True, "news": False}


# ---- Sign in ------------------------------------------------------------------------------------
class AuthStart(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class AuthVerify(AuthStart):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


@router.get("/auth/exists")
def auth_exists(request: Request, email: str = Query(min_length=5, max_length=254),
                db: Session = Depends(get_db)):
    """Tells the sign-in screen whether this email already has a Tap Tap account.

    Signing in is also how a shop is created, so an unknown email is not an error: the screen asks the
    person to confirm before a code is sent. Rate limited so it cannot be used to scan for addresses.
    """
    rate_limit(request, "auth_exists", 30, 60)
    value = email.strip().lower()
    if not mailer.is_email(value):
        raise ApiError(422, "invalid_email", "That email address does not look right")
    user = db.scalar(select(User).where(User.email == value, User.deleted_at.is_(None)))
    return {"exists": user is not None}


@router.post("/auth/start")
def auth_start(body: AuthStart, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "auth_start", 10, 60)
    email = body.email.strip().lower()
    if not mailer.is_email(email):
        raise ApiError(422, "invalid_email", "That email address does not look right")
    recent = db.scalar(select(func.count(LoginCode.id)).where(
        LoginCode.email == email, LoginCode.created_at > utcnow() - timedelta(hours=1))) or 0
    if recent >= MAX_CODES_PER_HOUR:
        raise ApiError(429, "too_many_codes", "Too many codes requested for this email. Try again in an hour.")
    code = _digits(6)
    settings = get_settings()
    out: dict = {"sent": True, "expires_in_seconds": int(CODE_TTL.total_seconds())}
    if settings.auth_dev_codes:
        out["dev_code"] = code  # test servers only: lets the app be tried without a mail server
    else:
        try:
            subject, text, page = email_templates.sign_in_code(code, int(CODE_TTL.total_seconds() // 60))
            mailer.send_email(email, subject, text, page)
        except mailer.MailError as exc:
            status = 503 if exc.code == "email_not_configured" else 502
            raise ApiError(status, exc.code, "We could not send the sign-in email. Try again shortly.") from exc
    db.add(LoginCode(email=email, code_hash=_code_hash(email, code), expires_at=utcnow() + CODE_TTL))
    db.commit()
    return out


@router.post("/auth/verify")
def auth_verify(body: AuthVerify, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "auth_verify", 20, 60)
    email = body.email.strip().lower()
    row = db.scalar(select(LoginCode).where(LoginCode.email == email, LoginCode.used.is_(False))
                    .order_by(LoginCode.created_at.desc()).limit(1))
    bad = ApiError(401, "invalid_code", "That code is wrong or has expired. Ask for a new one.")
    if not row or as_utc(row.expires_at) < utcnow() or row.attempts >= MAX_CODE_ATTEMPTS:
        raise bad
    row.attempts += 1
    if not hmac.compare_digest(row.code_hash, _code_hash(email, body.code)):
        db.commit()
        raise bad
    row.used = True
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        tenant = Tenant(name=email[:120], type="merchant")
        db.add(tenant)
        db.flush()
        user = User(email=email, tenant_id=tenant.id)
        db.add(user)
        db.flush()
    token = issue_key(db, user.tenant_id, scope="owner", ttl=OWNER_SESSION_TTL, user_id=user.id)
    db.commit()
    merchants = db.scalars(select(Merchant).where(Merchant.tenant_id == user.tenant_id).order_by(Merchant.created_at)).all()
    live = [m for m in merchants if m.status != "closed"]
    return {"token": token, "role": "owner", "user": user_dict(user),
            "merchant": merchant_dict(live[0]) if live else None}


@router.post("/auth/logout")
def auth_logout(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    p.key.revoked = True
    db.commit()
    return {"signed_out": True}


@router.post("/auth/logout_all")
def auth_logout_all(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """Owner only: sign out every owner session and staff phone of this shop."""
    current_user(db, p)
    keys = db.scalars(select(ApiKey).where(ApiKey.tenant_id == p.tenant.id, ApiKey.scope.in_(("owner", "device")),
                                           ApiKey.revoked.is_(False))).all()
    for k in keys:
        k.revoked = True
    db.commit()
    return {"signed_out": len(keys)}


# ---- Owner profile ------------------------------------------------------------------------------
class MeUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    notifications: dict[str, bool] | None = None


class PinSet(BaseModel):
    pin: str = Field(pattern=r"^\d{4,6}$")
    current_pin: str | None = None


class DeleteAccount(BaseModel):
    confirm: str


@router.get("/me")
def me(p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    if p.is_device:
        m = db.get(Merchant, p.key.merchant_id)
        return {"role": "staff", "label": p.key.label, "merchant": merchant_dict(m) if m else None}
    user = current_user(db, p)
    merchants = db.scalars(select(Merchant).where(Merchant.tenant_id == p.tenant.id).order_by(Merchant.created_at)).all()
    live = [m for m in merchants if m.status != "closed"]
    return {"role": "owner", "user": {**user_dict(user), "is_admin": admin.is_admin_email(user.email)},
            "face_check": facecheck.enabled(),  # the app offers the face check only when this is true
            "merchant": merchant_dict(live[0]) if live else None}


class PhoneStart(BaseModel):
    phone: str = Field(min_length=5, max_length=20, description="With country code, e.g. +919876543210")


class PhoneVerify(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/me/phone/start")
def phone_start(body: PhoneStart, request: Request, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    rate_limit(request, "phone_start", 10, 60)
    user = current_user(db, p)
    phone = body.phone.strip().replace(" ", "")
    if not phonefmt.is_phone(phone):
        raise ApiError(422, "invalid_phone", "Enter the number with its country code, like +919876543210")
    taken = db.scalar(select(User).where(User.phone == phone, User.phone_verified_at.is_not(None), User.id != user.id, User.deleted_at.is_(None)))
    if taken:
        raise ApiError(409, "phone_in_use", "That number is already verified on another account")
    recent = db.scalar(select(func.count(PhoneCode.id)).where(PhoneCode.user_id == user.id, PhoneCode.created_at > utcnow() - timedelta(hours=1))) or 0
    if recent >= MAX_CODES_PER_HOUR:
        raise ApiError(429, "too_many_codes", "Too many codes requested. Try again in an hour.")
    code = _digits(6)
    out: dict = {"sent": True, "expires_in_seconds": int(CODE_TTL.total_seconds())}
    if get_settings().auth_dev_codes:
        out["dev_code"] = code
    else:
        try:
            subject, text, page = email_templates.phone_code(phone, code, int(CODE_TTL.total_seconds() // 60))
            mailer.send_email(user.email, subject, text, page)
        except mailer.MailError as exc:
            raise ApiError(503 if exc.code == "email_not_configured" else 502, exc.code, "We could not send the email. Try again shortly.") from exc
    db.add(PhoneCode(user_id=user.id, phone=phone, code_hash=_code_hash(f"{user.id}:{phone}", code), expires_at=utcnow() + CODE_TTL))
    db.commit()
    return out


@router.post("/me/phone/verify")
def phone_verify(body: PhoneVerify, request: Request, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    rate_limit(request, "phone_verify", 20, 60)
    user = current_user(db, p)
    row = db.scalar(select(PhoneCode).where(PhoneCode.user_id == user.id, PhoneCode.used.is_(False)).order_by(PhoneCode.created_at.desc()).limit(1))
    bad = ApiError(401, "invalid_code", "That code is wrong or has expired. Ask for a new one.")
    if not row or as_utc(row.expires_at) < utcnow() or row.attempts >= MAX_CODE_ATTEMPTS:
        raise bad
    row.attempts += 1
    if not hmac.compare_digest(row.code_hash, _code_hash(f"{user.id}:{row.phone}", body.code)):
        db.commit()
        raise bad
    row.used = True
    user.phone, user.phone_verified_at = row.phone, utcnow()
    db.commit()
    return user_dict(user)


@router.patch("/me")
def me_update(body: MeUpdate, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    if body.name is not None:
        user.name = body.name.strip() or None
    if body.notifications is not None:
        merged = dict(user.notifications or DEFAULT_NOTIFICATIONS)
        merged.update({k: v for k, v in body.notifications.items() if k in DEFAULT_NOTIFICATIONS})
        user.notifications = merged
    db.commit()
    return user_dict(user)


@router.post("/me/pin")
def me_pin(body: PinSet, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = current_user(db, p)
    if user.pin_hash:
        check_pin(user, body.current_pin, "The current PIN is wrong")
    user.pin_hash = _pin_hash(body.pin)
    db.commit()
    return {"has_pin": True}


@router.post("/me/delete")
def me_delete(body: DeleteAccount, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """Close the shop and remove the owner's personal details. Payment records are kept (legal record)."""
    user = current_user(db, p)
    if body.confirm != "DELETE":
        raise ApiError(422, "confirm_required", 'Type DELETE to confirm')
    for m in db.scalars(select(Merchant).where(Merchant.tenant_id == p.tenant.id)).all():
        m.status = "closed"
        m.address = m.tax_id = m.bank_holder = m.bank_last4 = m.bank_code = m.bank_upi = m.bank_status = None
    for k in db.scalars(select(ApiKey).where(ApiKey.tenant_id == p.tenant.id)).all():
        k.revoked = True
    user.email, user.name, user.pin_hash, user.notifications = f"deleted+{user.id}@deleted.invalid", None, None, None
    user.phone, user.phone_verified_at = None, None
    user.deleted_at = utcnow()
    db.commit()
    return {"deleted": True}


# ---- Shop profile -------------------------------------------------------------------------------
class Bank(BaseModel):
    """Where payouts go: a bank account, or (India) just a UPI ID."""
    holder: str = Field(min_length=2, max_length=120)
    account_number: str | None = Field(default=None, pattern=r"^\d{6,20}$")
    code: str | None = Field(default=None, min_length=4, max_length=20, description="IFSC in India, routing number in the US")
    upi_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{2,64}@[A-Za-z][A-Za-z0-9]{1,30}$", description="For example name@okhdfcbank")
    pan: str | None = Field(default=None, pattern=r"^[A-Za-z]{5}\d{4}[A-Za-z]$", description="Only for a registered business. Sent to Razorpay, never stored")

    @model_validator(mode="after")
    def _one_way_to_be_paid(self):
        if self.upi_id and (self.account_number or self.code):
            raise ValueError("Give either a UPI ID or a bank account, not both")
        if not self.upi_id and not (self.account_number and self.code):
            raise ValueError("Give a UPI ID, or an account number with its code")
        return self


class MerchantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    business_type: str | None = Field(default=None, max_length=60)
    address: str | None = Field(default=None, max_length=300)
    tax_id: str | None = Field(default=None, max_length=40)
    pos_device_id: str | None = Field(default=None, max_length=80, description="Razorpay POS device card taps are pushed to (India)")
    pos_store_id: str | None = Field(default=None, max_length=80)
    staff_charge_limit_minor: int | None = Field(default=None, ge=0, description="0 removes the limit")
    gst_rate_bps: int | None = Field(default=None, ge=-1, le=4000, description="GST included in prices, in basis points (1800 = 18%). -1 turns GST invoices off")
    bank: Bank | None = None


class DocumentIn(BaseModel):
    doc_type: str = Field(pattern="^(aadhaar|pan|passport)$")
    image_base64: str = Field(min_length=100, max_length=9_000_000)
    consent: bool


@router.post("/merchants/{merchant_id}/documents")
def submit_document(merchant_id: str, body: DocumentIn, request: Request, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    """The image is read in memory and thrown away. Only the checked result goes to a person for review."""
    rate_limit(request, "documents", 5, 3600)
    m = merchant_for(db, p, merchant_id)
    if not body.consent:
        raise ApiError(422, "consent_required", "You need to agree to the document check first")
    try:
        data = base64.b64decode(body.image_base64, validate=True)
    except Exception:
        raise ApiError(422, "invalid_image", "That image could not be read") from None
    mime = kyc.sniff(data)
    if not mime or len(data) > kyc.MAX_BYTES:
        raise ApiError(422, "invalid_image", "Send a JPEG or PNG photo under 6 MB")
    read = kyc.read_document(data, mime)
    del data
    owner = current_user(db, p) if p.is_owner else None
    feats = kyc.features(body.doc_type, read, owner.name if owner else None, m.name)
    tap.open_document_case(db, m, feats, utcnow())
    return {"received": True, "message": "Thanks. Your document is waiting for a review."}


@router.post("/me/documents")
def my_document(body: DocumentIn, request: Request, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """A customer's own ID check. Same rules as a shop's: the image is read in memory and thrown away."""
    if not p.is_owner:
        raise ApiError(403, "forbidden", "Sign in with your own account to do this")
    rate_limit(request, "documents", 5, 3600)
    user = current_user(db, p)
    if not body.consent:
        raise ApiError(422, "consent_required", "You need to agree to the document check first")
    try:
        data = base64.b64decode(body.image_base64, validate=True)
    except Exception:
        raise ApiError(422, "invalid_image", "That image could not be read") from None
    mime = kyc.sniff(data)
    if not mime or len(data) > kyc.MAX_BYTES:
        raise ApiError(422, "invalid_image", "Send a JPEG or PNG photo under 6 MB")
    read = kyc.read_document(data, mime)
    del data
    feats = kyc.features(body.doc_type, read, user.name, None)
    tap.open_document_case(db, None, feats, utcnow(), user=user)
    return {"received": True, "message": "Thanks. Your document is waiting for a review."}


class FaceIn(BaseModel):
    frames: list[str] = Field(min_length=facecheck.MIN_FRAMES, max_length=facecheck.MAX_FRAMES)
    reference_base64: str | None = None  # the face on the ID, kept in the app only until this call
    consent: bool


@router.post("/me/face")
def my_face(body: FaceIn, request: Request, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """A short selfie clip (the person turns their head). Measured by a VisionaryX server and thrown away; a person reviews the numbers."""
    if not p.is_owner:
        raise ApiError(403, "forbidden", "Sign in with your own account to do this")
    if not facecheck.enabled():
        raise ApiError(503, "face_check_unavailable", "The face check is not set up yet")
    with facecheck.slot():
        rate_limit(request, "face", 5, 3600)
        user = current_user(db, p)
        if not body.consent:
            raise ApiError(422, "consent_required", "You need to agree to the face check first")
        # The reference is the photo the ID check has just read, so it may be as large as that check allows.
        pics = [(f, facecheck.MAX_FRAME_BYTES, "Send JPEG or PNG frames under 2 MB each") for f in body.frames]
        if body.reference_base64:
            pics.append((body.reference_base64, kyc.MAX_BYTES, "Send a JPEG or PNG photo of the ID under 6 MB"))
        for b64, limit, message in pics:
            if len(b64) > limit * 4 // 3 + 4:
                raise ApiError(422, "invalid_image", message)
            try:
                data = base64.b64decode(b64, validate=True)
            except Exception:
                raise ApiError(422, "invalid_image", "A frame could not be read") from None
            if not kyc.sniff(data) or len(data) > limit:
                raise ApiError(422, "invalid_image", message)
        consented_at = utcnow()
        db.commit()  # hand the database connection back: the face server may take a while, and payments need the connections
        feats = facecheck.features(facecheck.measure(body.frames, body.reference_base64 or None))
        tap.open_face_case(db, user, feats, consented_at)
    return {"received": True, "message": "Thanks. Your face check is waiting for a review."}


@router.patch("/merchants/{merchant_id}")
def merchant_update(merchant_id: str, body: MerchantUpdate, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    m = merchant_for(db, p, merchant_id)
    for field in ("name", "business_type", "address", "tax_id", "pos_device_id", "pos_store_id"):
        value = getattr(body, field)
        if value is not None:
            setattr(m, field, value.strip() or None if field != "name" else value.strip())
    if body.staff_charge_limit_minor is not None:
        m.staff_charge_limit_minor = body.staff_charge_limit_minor or None
    if body.gst_rate_bps is not None:
        if body.gst_rate_bps < 0:
            m.gst_rate_bps = None
        else:
            if m.country != "IN":
                raise ApiError(422, "gst_india_only", "GST invoices are for shops in India")
            if not tax.valid_gstin(m.tax_id):
                raise ApiError(422, "gstin_required", "Add a valid 15-character GSTIN before turning on GST invoices")
            m.gst_rate_bps = body.gst_rate_bps
    if body.bank:
        # Only what is needed to show "account ending 4821"; the full number is not stored.
        if body.bank.upi_id and m.country != "IN":
            raise ApiError(422, "upi_india_only", "UPI payouts are for shops in India")
        m.bank_holder = body.bank.holder.strip()
        if body.bank.upi_id:
            m.bank_upi, m.bank_last4, m.bank_code = body.bank.upi_id.strip().lower(), None, None
        else:
            m.bank_upi, m.bank_last4, m.bank_code = None, body.bank.account_number[-4:], body.bank.code.strip().upper()
        m.bank_status = "submitted"
        if settlement.route_enabled(m):
            # Razorpay is asked first, with the full account number that we never keep. If it refuses, nothing is saved.
            try:
                settlement.link_merchant(m, current_user(db, p) if p.is_owner else None, body.bank, body.bank.pan)
            except ApiError:
                db.rollback()
                raise
    db.commit()
    if body.bank:
        tap.on_payout_submitted(db, m)  # Tap looks at it and waits for a person; nothing changes by itself
    return merchant_dict(m)


# ---- Staff phones -------------------------------------------------------------------------------
class JoinRequest(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")
    name: str = Field(min_length=1, max_length=80)


@router.post("/merchants/{merchant_id}/join_codes", status_code=201)
def create_join_code(merchant_id: str, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    m = merchant_for(db, p, merchant_id)
    code = _digits(6)
    db.add(JoinCode(merchant_id=m.id, code_hash=_code_hash("join", code), expires_at=utcnow() + CODE_TTL))
    db.commit()
    return {"code": code, "expires_in_seconds": int(CODE_TTL.total_seconds())}


@router.post("/join")
def join_shop(body: JoinRequest, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "join", 10, 60)  # 6 digits: keep guessing slow
    row = db.scalar(select(JoinCode).where(JoinCode.code_hash == _code_hash("join", body.code), JoinCode.used.is_(False))
                    .order_by(JoinCode.created_at.desc()).limit(1))
    if not row or as_utc(row.expires_at) < utcnow():
        raise ApiError(401, "invalid_code", "That code is wrong or has expired. Ask the owner for a new one.")
    m = db.get(Merchant, row.merchant_id)
    if not m or m.status == "closed":
        raise ApiError(401, "invalid_code", "That code is wrong or has expired. Ask the owner for a new one.")
    row.used = True
    token = issue_key(db, m.tenant_id, scope="device", merchant_id=m.id, ttl=STAFF_DEVICE_TTL, label=body.name.strip())
    db.commit()
    return {"token": token, "role": "staff", "merchant": merchant_dict(m)}


@router.get("/merchants/{merchant_id}/devices")
def list_devices(merchant_id: str, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    m = merchant_for(db, p, merchant_id)
    keys = db.scalars(select(ApiKey).where(ApiKey.merchant_id == m.id, ApiKey.scope == "device", ApiKey.revoked.is_(False))
                      .order_by(ApiKey.created_at.desc())).all()
    live = [k for k in keys if not k.expires_at or as_utc(k.expires_at) > utcnow()]
    return {"data": [{"id": k.id, "label": k.label or "Phone", "added_at": k.created_at.isoformat()} for k in live]}


@router.post("/devices/{key_id}/revoke")
def revoke_device(key_id: str, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    key = db.get(ApiKey, key_id)
    if not key or key.tenant_id != p.tenant.id or key.scope != "device":
        raise ApiError(404, "not_found", "Phone not found")
    key.revoked = True
    db.commit()
    return {"revoked": True}


# ---- Sales by day -------------------------------------------------------------------------------
@router.get("/merchants/{merchant_id}/daily")
def daily_totals(merchant_id: str, days: int = Query(default=7, ge=1, le=31), p: Principal = Depends(require_principal),
                 db: Session = Depends(get_db)):
    """Totals for the last N UTC days, newest first. Payout dates come from the payment provider, not from here."""
    merchant_for(db, p, merchant_id)
    today = datetime.now(timezone.utc).date()
    out = []
    for i in range(days):
        start = datetime.combine(today - timedelta(days=i), dtime.min, tzinfo=timezone.utc)
        s = service.daily_summary(db, merchant_id, start, start + timedelta(days=1))
        out.append({k: s[k] for k in ("date", "payments_captured", "gross_minor", "refunded_minor", "net_minor")})
    currency = limits.get_country(db.get(Merchant, merchant_id).country).currency
    return {"currency": currency, "data": out}
