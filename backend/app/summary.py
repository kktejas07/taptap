"""Daily sales summary email to shop owners: the previous UTC day, once per shop, only if there were sales."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import email_templates, mailer, service
from .config import get_settings
from .models import DailySummarySent, Merchant, User


def _money(minor: int, currency: str | None) -> str:
    return f"{currency or ''} {minor / 100:,.2f}".strip()


def send_daily_summaries(db: Session, now: datetime | None = None) -> int:
    """Email yesterday's summary for every shop that has not had it yet. Returns how many emails were sent.
    Each shop is handled once: a failed send is not retried, so a mail outage never turns into a flood."""
    s = get_settings()
    now = now or datetime.now(timezone.utc)
    if now.hour < s.daily_summary_hour_utc or not (s.postal_url and s.postal_api_key and s.postal_from):
        return 0
    day = (now - timedelta(days=1)).date()
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    sent = 0
    done = select(DailySummarySent.merchant_id).where(DailySummarySent.day == day.isoformat())
    for m in db.scalars(select(Merchant).where(Merchant.id.not_in(done))).all():
        if (m.status or "active") == "closed":
            continue
        try:
            db.add(DailySummarySent(merchant_id=m.id, day=day.isoformat()))
            db.commit()  # claim the day first: two servers can never both send it
        except IntegrityError:
            db.rollback()
            continue
        out = service.daily_summary(db, m.id, start, start + timedelta(days=1))
        if not out["payments_captured"]:
            continue
        owners = db.scalars(select(User).where(User.tenant_id == m.tenant_id, User.deleted_at.is_(None))).all()
        for u in owners:
            if (u.notifications or {}).get("daily_summary", True) is False:
                continue
            cur = out["currency"]
            subject, text, page = email_templates.daily_summary(
                shop=m.name, day=day, currency=cur, payments=out["payments_captured"],
                gross_minor=out["gross_minor"], refunded_minor=out["refunded_minor"],
                net_minor=out["net_minor"], methods=out["by_method"])
            try:
                mailer.send_email(u.email, subject, text, page)
                sent += 1
            except mailer.MailError:
                pass
    return sent
