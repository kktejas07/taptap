"""Payment-event alerts beyond push: email (Postal), SMS and WhatsApp through generic HTTPS gateways.

Channels are configured separately and stay off until configured (see config.py): each gateway is
POST {"to","from","text"} with a bearer key, so any provider with that shape — or a small bridge to
Twilio/MSG91/etc. — can be plugged in without code changes. Sending never blocks or fails a payment:
recipients and texts are built synchronously, the HTTP calls run on background threads and errors are
dropped, exactly like push.py. Shop alerts respect the owner's notification preferences (paid /
declined / needs_review / refunds); customer approval requests are not pref-gated.
"""
from __future__ import annotations

import threading

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import email_templates, mailer
from .config import get_settings
from .models import Merchant, Payment, User
from .push import money

# event kind -> owner preference key (None = always send)
_PREF = {"captured": "paid", "declined": "declined", "needs_review": "needs_review",
         "refund_succeeded": "refunds", "refund_failed": "refunds",
         "released": "paid", "settlement_failed": "paid"}
_SHORT = {
    "captured": "{amount} received at {shop} via Tap Tap.",
    "declined": "Tap Tap: {amount} at {shop} was declined. No money moved.",
    "needs_review": "Tap Tap: {amount} at {shop} needs a check — money arrived after the bill closed.",
    "refund_succeeded": "Tap Tap: refund of {amount} at {shop} completed.",
    "refund_failed": "Tap Tap: refund of {amount} at {shop} failed. Please check the app.",
    "approval": "Tap Tap: {shop} is asking you to approve {amount}. Open the app to approve or decline.",
    "released": "Tap Tap: {amount} for {shop} was released to your payout account.",
    "settlement_failed": "Tap Tap: releasing {amount} for {shop} to your payout account failed. We will retry automatically.",
}


class AlertError(Exception):
    """The SMS/WhatsApp gateway is not configured or refused the message."""


def _spawn(fn, *args) -> None:
    threading.Thread(target=fn, args=args, daemon=True).start()


def _gateway(kind: str, to: str, text: str, client: httpx.Client | None = None) -> str:
    s = get_settings()
    url = s.sms_url if kind == "sms" else s.whatsapp_url
    key = s.sms_api_key if kind == "sms" else s.whatsapp_api_key
    sender = s.sms_from if kind == "sms" else s.whatsapp_from
    if not (url and key and sender):
        raise AlertError(f"{kind} gateway not configured")
    try:
        resp = (client or httpx.Client(timeout=15)).post(
            url.rstrip("/"), json={"to": to, "from": sender, "text": text},
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    except httpx.HTTPError as exc:
        raise AlertError(f"{kind} gateway unreachable: {exc}") from exc
    if resp.status_code >= 400:
        raise AlertError(f"{kind} gateway {resp.status_code}")
    return ""


def send_sms(to: str, text: str, client: httpx.Client | None = None) -> str:
    return _gateway("sms", to, text, client)


def send_whatsapp(to: str, text: str, client: httpx.Client | None = None) -> str:
    return _gateway("whatsapp", to, text, client)


def _owner(db: Session, merchant: Merchant) -> User | None:
    return db.scalar(select(User).where(User.tenant_id == merchant.tenant_id, User.deleted_at.is_(None))
                     .order_by(User.created_at))


def _prefs_on(user: User, kind: str) -> bool:
    key = _PREF.get(kind)
    if not key:
        return True
    return (user.notifications or {}).get(key, True) is not False


def _deliver(*, email_to: str | None, phone: str | None, shop: str, kind: str,
             amount_minor: int, currency: str, payment_id: str, detail: str | None = None) -> None:
    amount = money(amount_minor, currency)
    text = _SHORT.get(kind, "Tap Tap payment update: {amount} at {shop}.").format(amount=amount, shop=shop)
    from . import gateway_settings  # superadmin channel switches win over per-owner preferences

    eff = gateway_settings.effective()
    jobs = []
    if email_to and eff["email_alerts_enabled"]:
        subject, plain, page = email_templates.payment_alert(
            shop=shop, kind=kind, amount_minor=amount_minor, currency=currency, payment_id=payment_id, detail=detail)
        jobs.append((mailer.send_email, (email_to, subject, plain, page)))
    if phone and eff["sms_alerts_enabled"]:
        jobs.append((send_sms, (phone, text)))
    if phone and eff["whatsapp_alerts_enabled"]:
        jobs.append((send_whatsapp, (phone, text)))
    for fn, args in jobs:
        def run(f=fn, a=args):
            try:
                f(*a)
            except Exception:  # alerts never fail the payment that triggered them
                pass

        _spawn(run)


def notify_payment(db: Session, payment: Payment, kind: str) -> None:
    """Alert the shop owner (email/SMS/WhatsApp; push is sent separately by push.py) about kind:
    captured | declined | needs_review."""
    owner = _owner(db, payment.merchant)
    if not owner or not _prefs_on(owner, kind):
        return
    detail = payment.failure_reason if kind == "declined" and payment.failure_reason else None
    _deliver(email_to=owner.email, phone=owner.phone, shop=payment.merchant.name, kind=kind,
             amount_minor=payment.amount_minor, currency=payment.currency, payment_id=payment.id, detail=detail)


def notify_refund(db: Session, payment: Payment, refund, state: str) -> None:
    """Alert the shop owner about a refund outcome: state is refund_succeeded | refund_failed."""
    owner = _owner(db, payment.merchant)
    if not owner or not _prefs_on(owner, state):
        return
    _deliver(email_to=owner.email, phone=owner.phone, shop=payment.merchant.name, kind=state,
             amount_minor=refund.amount_minor, currency=payment.currency, payment_id=payment.id)


def notify_settlement(db: Session, payment: Payment, amount_minor: int, kind: str) -> None:
    """Alert the shop owner that a Route transfer released (or failed to release) this payment's share to
    their payout account: kind is released | settlement_failed. Razorpay then settles the linked account
    to the shop's bank/UPI on its own cycle."""
    owner = _owner(db, payment.merchant)
    if not owner or not _prefs_on(owner, kind):
        return
    _deliver(email_to=owner.email, phone=owner.phone, shop=payment.merchant.name, kind=kind,
             amount_minor=amount_minor, currency=payment.currency, payment_id=payment.id)


def notify_approval(db: Session, payment: Payment) -> None:
    """Alert the wallet customer (email/SMS/WhatsApp; push is sent separately by push.py)."""
    if not payment.customer_user_id:
        return
    user = db.get(User, payment.customer_user_id)
    if not user or user.deleted_at:
        return
    _deliver(email_to=user.email, phone=user.phone, shop=payment.merchant.name, kind="approval",
             amount_minor=payment.amount_minor, currency=payment.currency, payment_id=payment.id)
