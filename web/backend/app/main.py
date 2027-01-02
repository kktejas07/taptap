import asyncio
import hmac
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import date as date_type, datetime, time, timedelta, timezone

from fastapi import BackgroundTasks, Depends, FastAPI, Header, Query, Request
import html

from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import settlement, accounts, admin, alerts, email_templates, invoices, ledger, limits, mailer, migrate, push, service, summary, wallet, webhooks_out
from .auth import Principal, issue_key, merchant_for, require_principal, require_secret
from .config import get_settings
from .db import SessionLocal, engine, get_db
from .errors import ApiError
from sqlalchemy import func

from .models import Feedback, Merchant, Payment, PaymentEvent, Refund, Tenant, WebhookEndpoint
from .providers import get_adapter
from .ratelimit import RateLimitMiddleware, rate_limit
from .providers.base import ProviderError, WebhookVerificationError
from .schemas import (
    FeedbackCreate,
    ReceiptEmail,
    MerchantCreate,
    PaymentCreate,
    RefundCreate,
    SimulateRequest,
    TenantCreate,
    WebhookEndpointCreate,
    merchant_dict,
    payment_dict,
    refund_dict,
)
from .providers.base import NormalizedEvent
from .models import new_id

log = logging.getLogger("tappay.main")
DEVICE_TOKEN_TTL = timedelta(hours=12)


def _run_job(job) -> None:
    with SessionLocal() as db:
        job(db)


async def _webhook_worker() -> None:
    while True:
        await asyncio.sleep(30)
        for job in (service.expire_stale, service.reconcile_refunds, webhooks_out.deliver_due, summary.send_daily_summaries):
            try:
                await asyncio.to_thread(_run_job, job)
            except Exception:  # one failing job must not stop the others, and is tried again next round
                log.exception("background job %s failed", job.__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    if not settings.database_url.startswith("sqlite") and settings.admin_token == "dev-admin-token":
        raise RuntimeError("Set TAPPAY_ADMIN_TOKEN to a long random value before running against a real database")
    migrate.upgrade(engine)
    from . import gateway_settings as _gw  # saved Gateways-screen keys override the environment from boot

    with SessionLocal() as _db:
        _gw.load(_db)
    task = asyncio.create_task(_webhook_worker()) if get_settings().run_webhook_worker else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="Tap-to-Pay Platform API", version="0.1.0", lifespan=lifespan)


app.add_middleware(RateLimitMiddleware)  # added before CORS, so a refusal still carries the CORS headers
CORS_ALLOW_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
_origins = [o.strip() for o in get_settings().cors_origin.split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=CORS_ALLOW_METHODS,
                       allow_headers=["Authorization", "Content-Type", "Idempotency-Key"])


app.include_router(accounts.router)
app.include_router(wallet.router)
app.include_router(invoices.router)
app.include_router(admin.router)
app.include_router(push.router)


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status, headers=exc.headers,
                        content={"error": {"code": exc.code, "message": exc.message}})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    """FastAPI's usual answer repeats what was sent, which can be a photo or a PIN. Say only what is wrong and where."""
    return JSONResponse(status_code=422, content={"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]})


@app.get("/health")
def health():
    # Configured flags only (never key values): enough to verify a live deploy from outside the server.
    # Effective values include keys saved in the superadmin Gateways screen.
    from . import gateway_settings as _gw

    s, eff = get_settings(), _gw.effective()
    return {"ok": True, "provider_mode": s.provider_mode, "test_mode": s.provider_mode == "mock",
            "stripe_configured": bool(eff["stripe_secret_key"] and eff["stripe_webhook_secret"]),
            "razorpay_configured": bool(eff["razorpay_key_id"] and eff["razorpay_key_secret"] and eff["razorpay_webhook_secret"]),
            "razorpay_pos_enabled": eff["razorpay_pos_enabled"]}


# ---- Admin bootstrap ---------------------------------------------------------------------------
@app.post("/v1/admin/tenants", status_code=201)
def create_tenant(body: TenantCreate, request: Request, x_admin_token: str = Header(default=""), db: Session = Depends(get_db)):
    rate_limit(request, "admin_token", 20, 60)
    if not hmac.compare_digest(x_admin_token.encode(), get_settings().admin_token.encode()):
        raise ApiError(401, "unauthorized", "Bad admin token")
    tenant = Tenant(name=body.name, type=body.type)
    db.add(tenant)
    db.flush()
    key = issue_key(db, tenant.id)
    db.commit()
    return {"id": tenant.id, "name": tenant.name, "type": tenant.type, "secret_key": key}


# ---- Merchants and devices ---------------------------------------------------------------------
@app.post("/v1/merchants", status_code=201)
def create_merchant(body: MerchantCreate, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    country = body.country.upper()
    if not limits.get_country(country):
        raise ApiError(422, "unsupported_country", f"{country} is not supported")
    referrer = None
    if body.referral_code:
        referrer = db.scalar(select(Merchant).where(Merchant.referral_code == body.referral_code.strip().upper()))
        if not referrer:
            raise ApiError(422, "invalid_referral_code", "That referral code does not exist")
    m = Merchant(tenant_id=p.tenant.id, name=body.name, country=country, provider_account_id=body.provider_account_id,
                 terminal_location_id=body.terminal_location_id, pos_device_id=body.pos_device_id,
                 pos_store_id=body.pos_store_id, referred_by_id=referrer.id if referrer else None,
                 business_type=body.business_type, address=body.address, tax_id=body.tax_id)
    db.add(m)
    db.commit()
    return merchant_dict(m)


@app.get("/v1/merchants/{merchant_id}")
def get_merchant(merchant_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return merchant_dict(merchant_for(db, p, merchant_id))


@app.get("/v1/merchants/{merchant_id}/summary")
def merchant_summary(merchant_id: str, date: date_type | None = None, p: Principal = Depends(require_principal),
                     db: Session = Depends(get_db)):
    """End-of-day totals for a merchant (UTC day). Works with a device token, so the app can show it."""
    merchant_for(db, p, merchant_id)
    day = date or datetime.now(timezone.utc).date()
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    out = service.daily_summary(db, merchant_id, start, start + timedelta(days=1))
    avg, count = db.execute(select(func.avg(Feedback.rating), func.count(Feedback.id)).where(
        Feedback.merchant_id == merchant_id, Feedback.created_at >= start,
        Feedback.created_at < start + timedelta(days=1))).one()
    out["rating_count"], out["rating_avg"] = count, round(float(avg), 2) if avg is not None else None
    return out


@app.get("/v1/merchants/{merchant_id}/referral")
def merchant_referral(merchant_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    """Referral code and progress. A referral qualifies once the referred shop has one captured payment.
    This only tracks what is owed; paying the bonus is a manual or future step."""
    m = merchant_for(db, p, merchant_id)
    referred = db.scalars(select(Merchant.id).where(Merchant.referred_by_id == m.id)).all()
    paid_states = ("captured", "partially_refunded", "refunded")
    qualified = 0
    if referred:
        qualified = db.scalar(select(func.count(func.distinct(Payment.merchant_id))).where(
            Payment.merchant_id.in_(referred), Payment.state.in_(paid_states))) or 0
    bonus = limits.REFERRAL_BONUS_MINOR.get(m.country)
    return {"code": m.referral_code, "currency": limits.get_country(m.country).currency, "bonus_minor": bonus,
            "joined": len(referred), "qualified": qualified, "owed_minor": (bonus or 0) * qualified}


@app.post("/v1/merchants/{merchant_id}/device_tokens", status_code=201)
def create_device_token(merchant_id: str, p: Principal = Depends(require_secret), db: Session = Depends(get_db)):
    """Mint a short-lived key a phone can hold. Call this from your server after the merchant signs in."""
    merchant = merchant_for(db, p, merchant_id)
    token = issue_key(db, p.tenant.id, scope="device", merchant_id=merchant.id, ttl=DEVICE_TOKEN_TTL)
    db.commit()
    return {"token": token, "expires_in_seconds": int(DEVICE_TOKEN_TTL.total_seconds())}


@app.get("/v1/limits")
def get_limits(country: str = Query(min_length=2, max_length=2)):
    cfg = limits.get_country(country)
    if not cfg:
        raise ApiError(404, "not_found", f"No limits for {country.upper()}")
    return {"country": country.upper(), "currency": cfg.currency, "no_pin_limit_minor": cfg.no_pin_limit_minor,
            "pin_supported": cfg.pin_supported, "verified": cfg.verified, "note": cfg.note}


@app.post("/v1/terminal/connection_token")
def terminal_connection_token(merchant_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    merchant = merchant_for(db, p, merchant_id)
    try:
        adapter = service.resolve_adapter(merchant.country, "card_tap")
        return {"secret": adapter.connection_token(merchant.provider_account_id), "location_id": merchant.terminal_location_id}
    except service.MethodUnavailable as exc:
        raise ApiError(422, exc.code, exc.message) from exc
    except ProviderError as exc:
        raise ApiError(502, "provider_error", str(exc)) from exc


# ---- Payments ----------------------------------------------------------------------------------
def _owned_payment(db: Session, p: Principal, payment_id: str) -> Payment:
    payment = db.get(Payment, payment_id)
    if not payment:
        raise ApiError(404, "not_found", "Payment not found")
    merchant_for(db, p, payment.merchant_id)  # enforces tenant and device ownership
    return payment


@app.post("/v1/payments", status_code=201)
def create_payment(body: PaymentCreate, background: BackgroundTasks, request: Request,
                   idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=80),
                   p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    merchant = merchant_for(db, p, body.merchant_id)
    if merchant.status == "closed":
        raise ApiError(403, "shop_closed", "This shop's account is closed")
    if merchant.status == "suspended":
        raise ApiError(403, "shop_suspended", "This account is paused. Contact Tap Tap support")
    if get_settings().require_payout:
        if not (merchant.bank_upi or merchant.bank_last4):
            raise ApiError(403, "payout_required", "Add where your money should go (UPI ID or bank account) before taking payments")
        if settlement.route_enabled(merchant) and not merchant.provider_account_id:
            raise ApiError(403, "settlement_required", "Your payouts are not set up yet. Save your payout details again to finish.")
        if merchant.bank_status == "rejected":
            raise ApiError(403, "payout_rejected", "Your payout details need to be corrected before you can take payments")
    limit = merchant.staff_charge_limit_minor
    if p.is_device and limit and body.amount_minor > limit:
        raise ApiError(403, "over_staff_limit", "This amount is above the limit the owner set for staff phones")
    customer_id, pay_code = None, None
    if body.method == "taptap":
        replay = db.scalar(select(Payment).where(Payment.merchant_id == merchant.id, Payment.idempotency_key == idempotency_key))
        if not replay:
            if not body.pay_code:
                raise ApiError(422, "pay_code_required", "Enter the customer's Tap Tap code")
            pay_code, customer = wallet.resolve_pay_code(db, request, body.pay_code, merchant)
            customer_id = customer.id
            pay_code.used = True  # committed together with the payment
    payment, created = service.create_payment(
        db, merchant, amount_minor=body.amount_minor, currency=body.currency, method=body.method,
        reference=body.reference, idempotency_key=idempotency_key, customer_user_id=customer_id)
    if created and payment.method == "taptap":
        push.approval_requested(db, payment)
        alerts.notify_approval(db, payment)
    background.add_task(_deliver_now)
    return JSONResponse(payment_dict(payment), status_code=201 if created else 200)


@app.get("/v1/payments/{payment_id}")
def get_payment(payment_id: str, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    payment = _owned_payment(db, p, payment_id)
    service.reconcile_pos_payment(db, payment)  # POS poll fallback; the app already polls this endpoint
    out = payment_dict(payment)
    out["refunds"] = [refund_dict(r) for r in payment.refunds]
    out["events"] = [{"type": e.type, "created_at": e.created_at.isoformat(), "detail": e.detail}
                     for e in db.scalars(select(PaymentEvent).where(PaymentEvent.payment_id == payment_id)
                                         .order_by(PaymentEvent.created_at))]
    out["ledger_balance"] = ledger.balance(db, payment_id)
    return out


@app.get("/v1/payments")
def list_payments(merchant_id: str, limit: int = Query(default=25, ge=1, le=100),
                  p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    merchant_for(db, p, merchant_id)
    rows = db.scalars(select(Payment).where(Payment.merchant_id == merchant_id)
                      .order_by(Payment.created_at.desc()).limit(limit)).all()
    return {"data": [payment_dict(r) for r in rows]}


PAID_STATES = ("captured", "partially_refunded", "refunded")


def _receipt(payment: Payment, base_url: str) -> dict:
    return {"receipt_no": "TT-" + payment.id[-8:].upper(), "url": f"{base_url.rstrip('/')}/r/{payment.receipt_token}",
            "merchant_name": payment.merchant.name, "amount_minor": payment.amount_minor, "currency": payment.currency,
            "method": payment.method, "refunded_minor": payment.refunded_minor, "paid_at": payment.created_at.isoformat()}


@app.get("/v1/payments/{payment_id}/receipt")
def payment_receipt(payment_id: str, request: Request, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    payment = _owned_payment(db, p, payment_id)
    if payment.state not in PAID_STATES:
        raise ApiError(409, "invalid_state", "Only a paid payment has a receipt")
    return _receipt(payment, get_settings().public_base_url or str(request.base_url))


MAX_RECEIPT_EMAILS = 3  # per payment, so a phone cannot be used to spam an address


@app.post("/v1/payments/{payment_id}/receipt/email")
def email_receipt(payment_id: str, body: ReceiptEmail, request: Request, p: Principal = Depends(require_principal),
                  db: Session = Depends(get_db)):
    """Email the receipt link to the customer. The address is used once and not stored."""
    payment = _owned_payment(db, p, payment_id)
    if payment.state not in PAID_STATES:
        raise ApiError(409, "invalid_state", "Only a paid payment has a receipt")
    sent = db.scalar(select(func.count(PaymentEvent.id)).where(
        PaymentEvent.payment_id == payment.id, PaymentEvent.type == "receipt_emailed")) or 0
    if sent >= MAX_RECEIPT_EMAILS:
        raise ApiError(429, "too_many_receipts", "This receipt has already been emailed 3 times")
    r = _receipt(payment, get_settings().public_base_url or str(request.base_url))
    shop = payment.merchant.name
    subject, text, page = email_templates.receipt(
        shop=shop, amount_minor=payment.amount_minor, currency=payment.currency, receipt_no=r["receipt_no"],
        url=r["url"], method=payment.method, paid_at=payment.created_at, refunded_minor=payment.refunded_minor)
    try:
        mailer.send_email(body.to.strip(), subject, text, page)
    except mailer.MailError as exc:
        status = {"invalid_email": 422, "email_not_configured": 503}.get(exc.code, 502)
        raise ApiError(status, exc.code, str(exc) if exc.code != "email_failed" else "The receipt could not be emailed. Try again.") from exc
    db.add(PaymentEvent(payment_id=payment.id, type="receipt_emailed", detail=None))  # the address is not kept
    db.commit()
    return {"sent": True, "remaining": MAX_RECEIPT_EMAILS - sent - 1}


@app.get("/r/{token}", response_class=HTMLResponse)
def public_receipt(token: str, db: Session = Depends(get_db)):
    """Public receipt page the customer opens from a link. Shows no card, account or phone details."""
    payment = db.scalar(select(Payment).where(Payment.receipt_token == token))
    if not payment or payment.state not in PAID_STATES:
        return HTMLResponse("<h1>Receipt not found</h1>", status_code=404)
    amount = f"{payment.currency} {payment.amount_minor / 100:,.2f}"
    refunded = f"<tr><td>Refunded</td><td>{payment.currency} {payment.refunded_minor / 100:,.2f}</td></tr>" if payment.refunded_minor else ""
    method = {"card_tap": "Card tap", "taptap": "Tap Tap"}.get(payment.method, "UPI")
    paid_at = payment.created_at.strftime("%d %b %Y, %H:%M UTC")
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Receipt from {html.escape(payment.merchant.name)}</title>
<style>body{{font-family:Roboto,system-ui,sans-serif;background:#F5F6FA;color:#0F1A3D;margin:0;padding:24px}}
main{{max-width:420px;margin:0 auto;background:#fff;border:1px solid #DDE1EC;border-radius:22px;padding:28px}}
h1{{font-size:22px;margin:0 0 4px}}.amt{{font-size:44px;font-weight:900;margin:12px 0}}table{{width:100%;border-collapse:collapse}}
td{{padding:10px 0;border-top:1px solid #DDE1EC}}td:last-child{{text-align:right;font-weight:700}}
button{{margin-top:20px;width:100%;padding:16px;border:0;border-radius:16px;background:#2447F9;color:#fff;font-size:17px;font-weight:700}}
small{{display:block;margin-top:16px;color:#55607A}}@media print{{button{{display:none}}body{{background:#fff}}}}</style></head>
<body><main><h1>{html.escape(payment.merchant.name)}</h1><div>Payment receipt</div><div class="amt">{amount}</div>
<table><tr><td>Receipt no.</td><td>TT-{payment.id[-8:].upper()}</td></tr><tr><td>Paid by</td><td>{method}</td></tr>
<tr><td>Date</td><td>{paid_at}</td></tr>{refunded}</table>
<button onclick="window.print()">Print or save as PDF</button><small>Collected with Tap Tap. This receipt holds no card or account details.</small></main></body></html>""")


@app.post("/v1/payments/{payment_id}/feedback", status_code=201)
def payment_feedback(payment_id: str, body: FeedbackCreate, p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    payment = _owned_payment(db, p, payment_id)
    if payment.state not in PAID_STATES:
        raise ApiError(409, "invalid_state", "Feedback can only be left on a paid payment")
    if db.scalar(select(Feedback.id).where(Feedback.payment_id == payment.id)):
        raise ApiError(409, "already_rated", "This payment already has feedback")
    fb = Feedback(payment_id=payment.id, merchant_id=payment.merchant_id, rating=body.rating, tags=body.tags, note=body.note)
    db.add(fb)
    db.commit()
    return {"id": fb.id, "payment_id": payment.id, "rating": fb.rating}


@app.post("/v1/payments/{payment_id}/cancel")
def cancel_payment(payment_id: str, background: BackgroundTasks, p: Principal = Depends(require_principal),
                   db: Session = Depends(get_db)):
    payment = service.cancel_payment(db, _owned_payment(db, p, payment_id))
    background.add_task(_deliver_now)
    return payment_dict(payment)


@app.post("/v1/refunds", status_code=201)
def create_refund(body: RefundCreate, background: BackgroundTasks,
                  idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=8, max_length=80),
                  p: Principal = Depends(require_secret),
                  db: Session = Depends(get_db)):
    if p.is_owner:
        user = accounts.current_user(db, p)
        if user.pin_hash:
            accounts.check_pin(user, body.pin, "Enter your owner PIN to refund")
    refund, created = service.create_refund(db, _owned_payment(db, p, body.payment_id), body.amount_minor, body.reason,
                                            idempotency_key)
    background.add_task(_deliver_now)
    return JSONResponse(refund_dict(refund), status_code=201 if created else 200)


# ---- Developer webhooks ------------------------------------------------------------------------
@app.post("/v1/webhook_endpoints", status_code=201)
def create_webhook_endpoint(body: WebhookEndpointCreate, p: Principal = Depends(require_secret),
                            db: Session = Depends(get_db)):
    if webhooks_out.is_private(body.url):
        raise ApiError(422, "invalid_url", "Use an address that is reachable on the public internet")
    ep = WebhookEndpoint(tenant_id=p.tenant.id, url=body.url, secret=f"whsec_{secrets.token_urlsafe(24)}")
    db.add(ep)
    db.commit()
    return {"id": ep.id, "url": ep.url, "secret": ep.secret}  # secret is shown once


# ---- Inbound provider webhooks (verified by the adapter, no API key) ---------------------------
@app.post("/v1/providers/{provider}/webhook")
async def provider_webhook(provider: str, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        adapter = get_adapter(provider)
    except KeyError:
        raise ApiError(404, "not_found", "Unknown provider") from None
    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    try:
        event = adapter.parse_webhook(headers, body)
    except WebhookVerificationError as exc:
        raise ApiError(400, "invalid_signature", str(exc)) from exc
    # Off the event loop: this can wait for another request on the same payment, or call the provider.
    outcome = await run_in_threadpool(service.apply_event, db, provider, event)
    background.add_task(_deliver_now)
    return {"received": True, "outcome": outcome}


def _deliver_now() -> None:
    with SessionLocal() as db:
        webhooks_out.deliver_due(db)


# ---- Dev only: drive the mock provider ---------------------------------------------------------
@app.post("/v1/dev/payments/{payment_id}/simulate")
def simulate(payment_id: str, body: SimulateRequest, background: BackgroundTasks,
             p: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    if get_settings().provider_mode != "mock":
        raise ApiError(404, "not_found", "Only available in mock provider mode")
    payment = _owned_payment(db, p, payment_id)
    event = NormalizedEvent(new_id("sim"), f"payment.{body.outcome}", payment_id=payment.id,
                            failure_reason="simulated decline" if body.outcome == "declined" else None)
    outcome = service.apply_event(db, "mock", event)
    background.add_task(_deliver_now)
    return {"outcome": outcome, "payment": payment_dict(db.get(Payment, payment_id))}
