"""Double-entry ledger. Every posting group nets to zero (debits == credits).

Accounts:
  provider_receivable  money the provider owes us for captured payments
  merchant_payable     money we owe the merchant
  platform_fee_revenue our fee, taken at capture and not returned on refunds in this version
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import LedgerEntry, Payment

PROVIDER_RECEIVABLE = "provider_receivable"
MERCHANT_PAYABLE = "merchant_payable"
PLATFORM_FEE_REVENUE = "platform_fee_revenue"


def _post(db: Session, payment: Payment, refund_id: str | None, lines: list[tuple[str, str, int]]) -> None:
    debits = sum(a for _, d, a in lines if d == "debit")
    credits = sum(a for _, d, a in lines if d == "credit")
    assert debits == credits, f"unbalanced posting: {debits} != {credits}"
    for account, direction, amount in lines:
        if amount:
            db.add(LedgerEntry(payment_id=payment.id, refund_id=refund_id, account=account,
                               direction=direction, amount_minor=amount, currency=payment.currency))


def post_capture(db: Session, payment: Payment, fee_bps: int) -> None:
    fee = payment.amount_minor * fee_bps // 10_000
    _post(db, payment, None, [
        (PROVIDER_RECEIVABLE, "debit", payment.amount_minor),
        (MERCHANT_PAYABLE, "credit", payment.amount_minor - fee),
        (PLATFORM_FEE_REVENUE, "credit", fee),
    ])


def post_refund(db: Session, payment: Payment, refund_id: str, amount_minor: int) -> None:
    _post(db, payment, refund_id, [
        (MERCHANT_PAYABLE, "debit", amount_minor),
        (PROVIDER_RECEIVABLE, "credit", amount_minor),
    ])


def balance(db: Session, payment_id: str) -> dict[str, int]:
    """Net balance per account (debits minus credits) for one payment."""
    rows = db.execute(
        select(LedgerEntry.account, LedgerEntry.direction, func.sum(LedgerEntry.amount_minor))
        .where(LedgerEntry.payment_id == payment_id)
        .group_by(LedgerEntry.account, LedgerEntry.direction)
    ).all()
    out: dict[str, int] = {}
    for account, direction, total in rows:
        out[account] = out.get(account, 0) + (total if direction == "debit" else -total)
    return out
