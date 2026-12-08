"""Daily sales summary email to shop owners: the previous UTC day, once per shop, only if there were sales."""
from __future__ import annotations

import html
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import mailer, service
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
            methods = ", ".join(f"{k.replace('_', ' ')} {v['count']}" for k, v in out["by_method"].items())
            text = (f"Sales for {m.name} on {day:%d %b %Y} (UTC day)\n\nPayments: {out['payments_captured']}\n"
                    f"Total: {_money(out['gross_minor'], cur)}\nRefunded: {_money(out['refunded_minor'], cur)}\n"
                    f"Net: {_money(out['net_minor'], cur)}\nBy method: {methods}\n\nSent by Tap Tap. Turn this off in Notifications.")
            page = (f'<div style="font-family:Roboto,Arial,sans-serif;color:#0F1A3D;max-width:420px"><h2 style="margin:0 0 4px">{html.escape(m.name)}</h2>'
                    f'<p style="margin:0">Sales on {day:%d %b %Y} (UTC day)</p><p style="font-size:34px;font-weight:900;margin:14px 0">{_money(out["net_minor"], cur)}</p>'
                    f'<p>{out["payments_captured"]} payments · refunded {_money(out["refunded_minor"], cur)}<br>{html.escape(methods)}</p>'
                    f'<p style="color:#55607A;font-size:13px">Sent by Tap Tap. Turn this off in Notifications.</p></div>')
            try:
                mailer.send_email(u.email, f"Tap Tap sales for {day:%d %b}: {_money(out['net_minor'], cur)}", text, page)
                sent += 1
            except mailer.MailError:
                pass
    return sent
