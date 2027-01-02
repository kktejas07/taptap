"""Payment service: creates payments, applies verified provider events, refunds and cancels.

Everything that changes money state goes through here so the state machine, the append-only
event log, the ledger and the outbound webhooks stay consistent.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import alerts, ledger, limits, push, settlement, states, webhooks_out
from .config import get_settings
from .errors import ApiError
from .models import Merchant, Payment, PaymentEvent, ProviderEvent, Refund, as_utc, utcnow
from .providers import get_adapter, resolve_adapter
from .providers.base import CreatePaymentInput, NormalizedEvent, ProviderError, ProviderUnclear, RefundInput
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
    apply_event(db, "razorpay", NormalizedEvent(f"{prefix}:{ref}", "payment.captured", provider_ref=ref,
                                                provider_payment_ref=paid))
    return True


def cancel_payment(db: Session, payment: Payment) -> Payment:
    if payment.state not in (states.CREATED, states.REQUIRES_ACTION, states.AUTHORIZED):
        raise ApiError(409, "invalid_state", f"A {payment.state} payment cannot be cancelled")
    try:
        get_adapter(payment.provider).cancel(payment.provider_ref or "", payment.merchant.provider_account_id,
                                             device_id=payment.merchant.pos_device_id)
    except ProviderError as exc:
        raise ApiError(502, "provider_error", str(exc)) from exc
    if not _close(db, payment, "cancelled") and payment.state != states.CANCELLED:
        raise ApiError(409, "invalid_state", f"This payment was {payment.state} a moment ago, so it was not cancelled")
    return payment


def _close(db: Session, payment: Payment, why: str) -> bool:
    """Mark an unpaid payment cancelled, unless it was paid or closed while we were talking to the provider."""
    _lock(db, payment)
    open_ = payment.state in (states.CREATED, states.REQUIRES_ACTION, states.AUTHORIZED)
    if open_:
        payment.state = states.CANCELLED
        record(db, payment, why)
        _emit(db, payment, "payment.cancelled")
    db.commit()
    return open_


# ---------------------------------------------------------------------------------------------
def _find_payment(db: Session, event: NormalizedEvent, ask: str | None = None) -> Payment | None:
    """The payment an event is about. `ask` names a provider to ask when we do not know its payment id, which is so for
    payments made before those ids were stored."""
    if event.payment_id and (p := db.get(Payment, event.payment_id)):
        return p
    if event.provider_ref:  # a dispute names the provider's payment id, everything else the QR code or order
        return db.scalar(select(Payment).where(or_(Payment.provider_ref == event.provider_ref,
                                                   Payment.provider_payment_ref == event.provider_ref))) or (
            _ask_whose(db, ask, event.provider_ref) if ask else None)
    return None


def _ask_whose(db: Session, provider: str, pay_id: str) -> Payment | None:
    find = getattr(get_adapter(provider), "find_bill", None)
    try:
        bill = find(pay_id) if find else None
    except ProviderError as exc:
        db.rollback()  # forget the event too, so that the provider's next try is not taken for a repeat
        raise ApiError(502, "provider_error", "Could not look up the payment, send this again later") from exc
    payment = db.scalar(select(Payment).where(Payment.provider == provider, Payment.provider_ref == bill)) if bill else None
    if payment:
        payment.provider_payment_ref = pay_id
    return payment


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
        return _apply_dispute_event(db, provider, event)

    payment = _find_payment(db, event)
    if not payment:
        db.commit()
        return "unknown_payment"
    _lock(db, payment)
    target = _TARGET[event.kind]
    if target == states.CAPTURED and event.provider_payment_ref and not payment.provider_payment_ref:
        payment.provider_payment_ref = event.provider_payment_ref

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
def _lock(db: Session, payment: Payment) -> Payment:
    """Re-read the payment and hold its row until commit, so two requests, webhooks or polls that arrive together
    take turns instead of both acting on the same old state. (SQLite has no row locks; it is for local work only.)"""
    db.refresh(payment, with_for_update=True)
    return payment


def _refund_input(payment: Payment, refund: Refund) -> RefundInput:
    return RefundInput(refund_id=refund.id, payment_id=payment.id, payment_provider_ref=payment.provider_ref or "",
                       merchant_account_id=payment.merchant.provider_account_id, amount_minor=refund.amount_minor,
                       currency=payment.currency)


def create_refund(db: Session, payment: Payment, amount_minor: int | None, reason: str | None,
                  idempotency_key: str | None = None) -> tuple[Refund, bool]:
    """Returns (refund, created). A repeated idempotency key returns the original refund.

    The refund is saved before the provider is called, so nothing that happens in between (a crash, a lost answer)
    can leave money returned without a record of it. When the provider's answer is lost the refund stays pending,
    its amount stays reserved, and `reconcile_refunds` finds out what really happened.
    """
    _lock(db, payment)
    refunds = db.scalars(select(Refund).where(Refund.payment_id == payment.id)).all()
    if idempotency_key and (old := next((r for r in refunds if r.idempotency_key == idempotency_key), None)):
        db.commit()
        if amount_minor is not None and amount_minor != old.amount_minor:
            raise ApiError(409, "idempotency_conflict", "This Idempotency-Key was used with a different amount")
        return old, False
    if payment.state not in (states.CAPTURED, states.PARTIALLY_REFUNDED):
        raise ApiError(409, "invalid_state", f"A {payment.state} payment cannot be refunded")
    available = payment.amount_minor - sum(r.amount_minor for r in refunds if r.state != "failed")
    amount = amount_minor if amount_minor is not None else available
    if amount <= 0 or amount > available:
        raise ApiError(422, "invalid_amount", f"Refundable amount remaining is {available}")

    refund = Refund(payment_id=payment.id, amount_minor=amount, reason=reason, idempotency_key=idempotency_key)
    db.add(refund)
    db.flush()
    record(db, payment, "refund_requested", {"refund_id": refund.id, "amount_minor": amount})
    db.commit()

    try:
        result = get_adapter(payment.provider).refund(_refund_input(payment, refund))
    except ProviderUnclear as exc:
        record(db, payment, "refund_unconfirmed", {"refund_id": refund.id, "message": str(exc)[:300]})
        db.commit()
        return refund, True
    except ProviderError as exc:
        _settle_refund(db, payment, refund, "failed", message=str(exc))
        raise ApiError(502, "provider_error", str(exc)) from exc
    _settle_refund(db, payment, refund, result.state, provider_ref=result.provider_ref)
    return refund, True


def _settle_refund(db: Session, payment: Payment, refund: Refund, state: str, provider_ref: str | None = None,
                   message: str | None = None) -> str:
    """Record what the provider says about a refund. Safe to repeat, and safe when the webhook got here first."""
    _lock(db, payment)
    db.refresh(refund)
    if provider_ref and not refund.provider_ref:
        refund.provider_ref = provider_ref
    if state not in ("succeeded", "failed") or state == refund.state:
        db.commit()
        return "noop"
    if state == "succeeded":
        if refund.state == "failed":
            # The customer got the money after the shop was told they had not. The two messages may also have come in the
            # wrong order, or the shop may have paid them another way by now: book it, and have a person look.
            payment.needs_review = True
            record(db, payment, "refund_contradicted", {"refund_id": refund.id})
            _emit(db, payment, "payment.needs_review")
        _finalize_refund(db, payment, refund)
    elif refund.state == "succeeded":
        # The provider took back its own "succeeded" (the customer's bank returned the money). The books are left as
        # they are: a person has to pay the customer another way or correct them.
        payment.needs_review = True
        record(db, payment, "refund_returned", {"refund_id": refund.id, "message": (message or "")[:300] or None})
        _emit(db, payment, "payment.needs_review")
    else:
        refund.state = "failed"
        record(db, payment, "refund_failed", {"refund_id": refund.id, "message": (message or "")[:300] or None})
        webhooks_out.emit(db, payment.merchant.tenant_id, "refund.failed", refund_dict(refund))
    db.commit()
    alerts.notify_refund(db, payment, refund, "refund_succeeded" if state == "succeeded" else "refund_failed")
    return "applied"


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
        return _apply_outside_refund(db, event)
    return _settle_refund(db, db.get(Payment, refund.payment_id), refund, event.kind.removeprefix("refund."),
                          provider_ref=event.refund_provider_ref, message=event.failure_reason)


def _apply_outside_refund(db: Session, event: NormalizedEvent) -> str:
    """A refund somebody made in the provider's own dashboard. Book it, or the shop could refund the same money again."""
    payment = _find_payment(db, NormalizedEvent(event.event_id, event.kind, provider_ref=event.provider_payment_ref or event.provider_ref),
                            ask="razorpay" if event.provider_payment_ref else None)
    if not payment or event.kind != "refund.succeeded" or not event.refund_provider_ref or not event.amount_minor:
        db.commit()
        return "unknown_refund"
    _lock(db, payment)
    if db.scalar(select(Refund.id).where(Refund.provider_ref == event.refund_provider_ref)):
        db.commit()
        return "noop"
    if payment.state not in (states.CAPTURED, states.PARTIALLY_REFUNDED):  # e.g. money that came after a cancel: never booked as income
        record(db, payment, "refund_outside", {"provider_ref": event.refund_provider_ref, "amount_minor": event.amount_minor})
        db.commit()
        return "noted"
    refund = Refund(payment_id=payment.id, amount_minor=event.amount_minor, reason="Made in the payment provider's dashboard",
                    provider_ref=event.refund_provider_ref)
    db.add(refund)
    db.flush()
    return _settle_refund(db, payment, refund, "succeeded")


REFUND_CHECK_AFTER = timedelta(minutes=2)
REFUND_GIVE_UP_AFTER = timedelta(minutes=15)  # not at the provider by now: the request never got there
_refund_checks: dict[str, tuple[datetime, timedelta]] = {}  # refund id -> next check, wait before the one after


def reconcile_refunds(db: Session, now: datetime | None = None) -> int:
    """Ask the provider about refunds that are still pending, in case the answer or the webhook was lost.
    Checks each one less and less often, down to once an hour. Returns how many were settled."""
    now = now or utcnow()
    pending = db.scalars(select(Refund).where(Refund.state == "pending", Refund.created_at < now - REFUND_CHECK_AFTER)).all()
    for gone in _refund_checks.keys() - {r.id for r in pending}:
        del _refund_checks[gone]
    settled = 0
    for refund in pending:
        due, wait = _refund_checks.get(refund.id, (now, REFUND_CHECK_AFTER))
        if due > now:
            continue
        _refund_checks[refund.id] = (now + wait, min(wait * 2, timedelta(hours=1)))
        payment = db.get(Payment, refund.payment_id)
        find = getattr(get_adapter(payment.provider), "find_refund", None)
        if not find:  # this provider reports refunds by webhook only
            continue
        try:
            found = find(_refund_input(payment, refund))
        except ProviderError:
            continue
        if found:
            settled += _settle_refund(db, payment, refund, found.state, provider_ref=found.provider_ref) == "applied"
        elif not refund.provider_ref and as_utc(refund.created_at) < now - REFUND_GIVE_UP_AFTER:
            settled += _settle_refund(db, payment, refund, "failed", message="The provider never received it") == "applied"
    return settled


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


def _apply_dispute_event(db: Session, provider: str, event: NormalizedEvent) -> str:
    payment = _find_payment(db, event, ask=provider)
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
        expired += _close(db, payment, "expired")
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
