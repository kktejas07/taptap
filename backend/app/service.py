"""Payment service: creates payments, applies verified provider events, refunds and cancels.

Everything that changes money state goes through here so the state machine, the append-only
event log, the ledger and the outbound webhooks stay consistent.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import alerts, ledger, limits, push, settlement, states, webhooks_out
from .config import get_settings
from .errors import ApiError
from .models import Merchant, Payment, PaymentEvent, ProviderEvent, Refund, utcnow
from .providers import get_adapter, resolve_adapter
from .providers.base import CreatePaymentInput, NormalizedEvent, ProviderError, RefundInput
from .providers.registry import MethodUnavailable
from .schemas import payment_dict, refund_dict


def record(db: Session, payment: Payment, type_: str, detail: dict | None = None) -> None:
    db.add(PaymentEvent(payment_id=payment.id, type=type_, detail=detail))


def _emit(db: Session, payment: Payment, event_type: str) -> None:
    webhooks_out.emit(db, payment.merchant.tenant_id, event_type, payment_dict(payment))


def _replay(existing: Payment, amount_minor: int, currency: str, method: str) -> tuple[Payment, bool]:
    if (existing.amount_minor, existing.currency, existing.method) != (amount_minor, currency, method):
        raise ApiError(409, "idempotency_conflict", "This Idempotency-Key was used with different parameters")
    return existing, False


# ---------------------------------------------------------------------------------------------
def create_payment(db: Session, merchant: Merchant, *, amount_minor: int, currency: str, method: str,
                   reference: str | None, idempotency_key: str, customer_user_id: str | None = None) -> tuple[Payment, bool]:
    """Returns (payment, created). A repeated idempotency key returns the original payment."""
    currency = currency.upper()
    find = select(Payment).where(Payment.merchant_id == merchant.id, Payment.idempotency_key == idempotency_key)
    if (existing := db.scalar(find)):
        return _replay(existing, amount_minor, currency, method)

    cfg = limits.get_country(merchant.country)
    if not cfg:
        raise ApiError(422, "unsupported_country", f"{merchant.country} is not supported")
    if currency != cfg.currency:
        raise ApiError(422, "currency_mismatch", f"Merchants in {merchant.country} charge in {cfg.currency}")
    try:
        adapter = resolve_adapter(merchant.country, method)
    except MethodUnavailable as exc:
        raise ApiError(422, exc.code, exc.message) from exc

    payment = Payment(merchant_id=merchant.id, amount_minor=amount_minor, currency=currency, method=method,
                      idempotency_key=idempotency_key, reference=reference, provider=adapter.name,
                      customer_user_id=customer_user_id)
    payment.merchant = merchant
    db.add(payment)
    try:
        db.flush()
    except IntegrityError:  # a concurrent request with the same key won the race
        db.rollback()
        return _replay(db.scalar(find), amount_minor, currency, method)
    record(db, payment, "created")

    try:
        result = adapter.create_payment(CreatePaymentInput(
            payment_id=payment.id, merchant_account_id=merchant.provider_account_id, amount_minor=amount_minor,
            currency=currency, method=method, reference=reference,
            device_id=merchant.pos_device_id, store_id=merchant.pos_store_id, merchant_name=merchant.name))
    except ProviderError as exc:
        payment.state, payment.failure_reason = states.DECLINED, str(exc)[:300]
        record(db, payment, "provider_error", {"message": str(exc)[:300]})
        _emit(db, payment, "payment.declined")
        db.commit()
        alerts.notify_payment(db, payment, "declined")
        raise ApiError(502, "provider_error", str(exc)) from exc

    payment.provider_ref, payment.client_token, payment.next_action = result.provider_ref, result.client_token, result.next_action
    payment.state = states.REQUIRES_ACTION
    record(db, payment, "requires_action", {"provider": adapter.name})
    _emit(db, payment, "payment.requires_action")
    db.commit()
    return payment, True


_pos_poll_at: dict[str, float] = {}  # payment id -> last Razorpay poll (throttled to 10s)


def reconcile_pos_payment(db: Session, payment: Payment) -> bool:
    """Razorpay POS orders and UPI QR codes can also be learned by polling, not only by webhook (a webhook that
    cannot reach the server must not leave a paid bill showing as waiting). Best effort, throttled to 10s."""
    ref = payment.provider_ref or ""
    if payment.provider != "razorpay" or payment.state not in (states.CREATED, states.REQUIRES_ACTION):
        return False
    is_pos = payment.method == "card_tap" and ref.startswith("order_")
    is_qr = payment.method == "upi_qr" and ref.startswith("qr_")
    if not (is_pos or is_qr):
        return False
    now = time.monotonic()
    if now - _pos_poll_at.get(payment.id, 0) < 10:
        return False
    _pos_poll_at[payment.id] = now
    try:
        adapter = get_adapter("razorpay")
        paid = adapter.pos_payment_paid(ref) if is_pos else adapter.qr_payment_paid(ref, payment.merchant.provider_account_id)
    except ProviderError:
        return False
    if not paid:
        return False
    prefix = "pos-poll" if is_pos else "qr-poll"
    apply_event(db, "razorpay", NormalizedEvent(f"{prefix}:{ref}", "payment.captured", provider_ref=ref))
    return True


def cancel_payment(db: Session, payment: Payment) -> Payment:
    if payment.state not in (states.CREATED, states.REQUIRES_ACTION, states.AUTHORIZED):
        raise ApiError(409, "invalid_state", f"A {payment.state} payment cannot be cancelled")
    try:
        get_adapter(payment.provider).cancel(payment.provider_ref or "", payment.merchant.provider_account_id,
                                             device_id=payment.merchant.pos_device_id)
    except ProviderError as exc:
        raise ApiError(502, "provider_error", str(exc)) from exc
    payment.state = states.CANCELLED
    record(db, payment, "cancelled")
    _emit(db, payment, "payment.cancelled")
    db.commit()
    return payment


# ---------------------------------------------------------------------------------------------
def _find_payment(db: Session, event: NormalizedEvent) -> Payment | None:
    if event.payment_id and (p := db.get(Payment, event.payment_id)):
        return p
    if event.provider_ref:
        return db.scalar(select(Payment).where(Payment.provider_ref == event.provider_ref))
    return None


_TARGET = {"payment.captured": states.CAPTURED, "payment.declined": states.DECLINED, "payment.cancelled": states.CANCELLED}


def apply_event(db: Session, provider: str, event: NormalizedEvent) -> str:
    """Apply a verified provider event exactly once. Returns a short outcome label."""
    if event.kind == "ignored":
        return "ignored"
    db.add(ProviderEvent(provider=provider, event_id=event.event_id))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return "duplicate"

    if event.kind.startswith("refund."):
        return _apply_refund_event(db, event)
    if event.kind in ("transfer.processed", "transfer.failed"):
        return _apply_transfer_event(db, event)
    if event.kind == "account.status":
        return _apply_account_status_event(db, event)
    if event.kind.startswith("payment.dispute."):
        return _apply_dispute_event(db, event)

    payment = _find_payment(db, event)
    if not payment:
        db.commit()
        return "unknown_payment"
    target = _TARGET[event.kind]

    if target == states.CAPTURED and payment.state in states.DEAD_STATES:
        # Money moved after we declined or cancelled. Never drop this silently.
        payment.needs_review = True
        record(db, payment, "late_capture", {"state_was": payment.state})
        _emit(db, payment, "payment.needs_review")
        db.commit()
        push.payment_needs_review(db, payment)
        alerts.notify_payment(db, payment, "needs_review")
        return "needs_review"
    if payment.state == target:
        db.commit()
        return "noop"
    if not states.can_transition(payment.state, target):
        record(db, payment, "event_ignored", {"kind": event.kind, "state": payment.state})
        db.commit()
        return "ignored_out_of_order"

    payment.state = target
    if target == states.DECLINED:
        payment.failure_reason = (event.failure_reason or "declined")[:300]
    if target == states.CAPTURED:
        ledger.post_capture(db, payment, get_settings().platform_fee_bps)
    record(db, payment, event.kind)
    _emit(db, payment, event.kind)
    db.commit()
    if target == states.CAPTURED:
        settlement.after_capture(db, payment, get_settings().platform_fee_bps)
        push.payment_paid(db, payment)
        alerts.notify_payment(db, payment, "captured")
    elif target == states.DECLINED and payment.method != "taptap":
        push.payment_declined(db, payment)
        alerts.notify_payment(db, payment, "declined")
    return "applied"


# ---------------------------------------------------------------------------------------------
def create_refund(db: Session, payment: Payment, amount_minor: int | None, reason: str | None) -> Refund:
    if payment.state not in (states.CAPTURED, states.PARTIALLY_REFUNDED):
        raise ApiError(409, "invalid_state", f"A {payment.state} payment cannot be refunded")
    reserved = sum(r.amount_minor for r in payment.refunds if r.state != "failed")
    available = payment.amount_minor - reserved
    amount = amount_minor if amount_minor is not None else available
    if amount <= 0 or amount > available:
        raise ApiError(422, "invalid_amount", f"Refundable amount remaining is {available}")

    refund = Refund(payment_id=payment.id, amount_minor=amount, reason=reason)
    refund.payment = payment
    db.add(refund)
    db.flush()
    try:
        result = get_adapter(payment.provider).refund(RefundInput(
            refund_id=refund.id, payment_id=payment.id, payment_provider_ref=payment.provider_ref or "",
            merchant_account_id=payment.merchant.provider_account_id, amount_minor=amount, currency=payment.currency))
    except ProviderError as exc:
        refund.state = "failed"
        record(db, payment, "refund_failed", {"refund_id": refund.id, "message": str(exc)[:300]})
        db.commit()
        alerts.notify_refund(db, payment, refund, "refund_failed")
        raise ApiError(502, "provider_error", str(exc)) from exc

    refund.provider_ref = result.provider_ref
    record(db, payment, "refund_requested", {"refund_id": refund.id, "amount_minor": amount})
    if result.state == "succeeded":
        _finalize_refund(db, payment, refund)
    elif result.state == "failed":
        refund.state = "failed"
    db.commit()
    if refund.state == "succeeded":
        alerts.notify_refund(db, payment, refund, "refund_succeeded")
    elif refund.state == "failed":
        alerts.notify_refund(db, payment, refund, "refund_failed")
    return refund


def _finalize_refund(db: Session, payment: Payment, refund: Refund) -> None:
    refund.state = "succeeded"
    payment.refunded_minor += refund.amount_minor
    payment.state = states.REFUNDED if payment.refunded_minor >= payment.amount_minor else states.PARTIALLY_REFUNDED
    ledger.post_refund(db, payment, refund.id, refund.amount_minor)
    record(db, payment, "refund_succeeded", {"refund_id": refund.id})
    webhooks_out.emit(db, payment.merchant.tenant_id, "refund.succeeded", refund_dict(refund))


def _apply_refund_event(db: Session, event: NormalizedEvent) -> str:
    refund = db.get(Refund, event.refund_id) if event.refund_id else None
    if not refund and event.refund_provider_ref:
        refund = db.scalar(select(Refund).where(Refund.provider_ref == event.refund_provider_ref))
    if not refund:
        db.commit()
        return "unknown_refund"
    if refund.state != "pending":
        db.commit()
        return "noop"
    payment = db.get(Payment, refund.payment_id)
    if event.kind == "refund.succeeded":
        _finalize_refund(db, payment, refund)
    else:
        refund.state = "failed"
        record(db, payment, "refund_failed", {"refund_id": refund.id})
        webhooks_out.emit(db, payment.merchant.tenant_id, "refund.failed", refund_dict(refund))
    db.commit()
    alerts.notify_refund(db, payment, refund, "refund_succeeded" if refund.state == "succeeded" else "refund_failed")
    return "applied"


def _apply_transfer_event(db: Session, event: NormalizedEvent) -> str:
    payment = db.get(Payment, event.payment_id) if event.payment_id else None
    if not payment and event.transfer_ref:
        payment = db.scalar(select(Payment).where(Payment.transfer_ref == event.transfer_ref))
    if not payment:
        db.commit()
        return "unknown_transfer"
    new_state = "done" if event.kind == "transfer.processed" else "failed"
    changed = payment.transfer_state != new_state
    if event.transfer_ref and not payment.transfer_ref:
        payment.transfer_ref = event.transfer_ref
    payment.transfer_state = new_state
    record(db, payment, event.kind.replace(".", "_"),
           {"transfer_ref": event.transfer_ref, "reason": (event.failure_reason or "")[:300] or None})
    db.commit()
    if changed and new_state == "failed":
        net = payment.amount_minor - payment.amount_minor * get_settings().platform_fee_bps // 10_000
        alerts.notify_settlement(db, payment, net, "settlement_failed")
    return "applied" if changed else "noop"


def _apply_account_status_event(db: Session, event: NormalizedEvent) -> str:
    if not event.account_id or not event.account_status:
        db.commit()
        return "ignored"
    merchant = db.scalar(select(Merchant).where(Merchant.provider_account_id == event.account_id))
    if not merchant:
        db.commit()
        return "unknown_account"
    new_status = event.account_status[:24]
    if merchant.route_status == new_status:
        db.commit()
        return "noop"
    merchant.route_status = new_status
    db.commit()
    return "applied"


def _apply_dispute_event(db: Session, event: NormalizedEvent) -> str:
    payment = _find_payment(db, event)
    if not payment:
        db.commit()
        return "unknown_payment"
    detail = {"dispute_id": event.dispute_id, "reason": (event.failure_reason or "")[:300] or None}
    record(db, payment, event.kind.replace("payment.", "").replace(".", "_"), detail)
    if event.kind in ("payment.dispute.created", "payment.dispute.lost"):
        payment.needs_review = True
        if event.kind == "payment.dispute.created":
            _emit(db, payment, "payment.needs_review")
        db.commit()
        if event.kind == "payment.dispute.created":
            push.payment_needs_review(db, payment)
            alerts.notify_payment(db, payment, "needs_review")
        return "needs_review"
    db.commit()
    return "applied"


def expire_stale(db: Session, now: datetime | None = None) -> int:
    """Cancel payments nobody paid. Returns how many were expired.

    The provider is asked to cancel first; if it refuses (for example the customer just paid) the payment is
    left alone and retried on the next sweep, so a real payment is never marked cancelled by mistake.
    """
    cutoff = (now or utcnow()) - timedelta(minutes=get_settings().payment_expiry_minutes)
    stale = db.scalars(select(Payment).where(
        Payment.state.in_((states.CREATED, states.REQUIRES_ACTION)), Payment.created_at < cutoff)).all()
    expired = 0
    for payment in stale:
        try:
            get_adapter(payment.provider).cancel(payment.provider_ref or "", payment.merchant.provider_account_id,
                                                 device_id=payment.merchant.pos_device_id)
        except ProviderError:
            continue
        payment.state = states.CANCELLED
        record(db, payment, "expired")
        _emit(db, payment, "payment.cancelled")
        db.commit()
        expired += 1
    return expired


def daily_summary(db: Session, merchant_id: str, day_start: datetime, day_end: datetime) -> dict:
    """Totals for one merchant and one UTC day, in minor units. Refunds count on the day of the payment."""
    rows = db.scalars(select(Payment).where(
        Payment.merchant_id == merchant_id, Payment.created_at >= day_start, Payment.created_at < day_end)).all()
    paid = [r for r in rows if r.state in (states.CAPTURED, states.PARTIALLY_REFUNDED, states.REFUNDED)]
    by_method: dict[str, dict] = {}
    for r in paid:
        m = by_method.setdefault(r.method, {"count": 0, "gross_minor": 0})
        m["count"] += 1
        m["gross_minor"] += r.amount_minor
    gross = sum(r.amount_minor for r in paid)
    refunded = sum(r.refunded_minor for r in paid)
    return {
        "merchant_id": merchant_id, "date": day_start.date().isoformat(),
        "currency": paid[0].currency if paid else None,
        "payments_captured": len(paid), "gross_minor": gross, "refunded_minor": refunded, "net_minor": gross - refunded,
        "by_method": by_method,
        "declined": sum(1 for r in rows if r.state == states.DECLINED),
        "unpaid": sum(1 for r in rows if r.state in (states.CREATED, states.REQUIRES_ACTION, states.CANCELLED)),
        "needs_review": sum(1 for r in rows if r.needs_review),
    }
