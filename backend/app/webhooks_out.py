"""Outbound webhooks to developers: signed, retried with backoff for 72 hours."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import WebhookDelivery, WebhookEndpoint, as_utc, new_id, utcnow

MAX_AGE = timedelta(hours=72)
MAX_BACKOFF = timedelta(hours=1)


def sign(secret: str, timestamp: int, body: str) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()


def emit(db: Session, tenant_id: str, event_type: str, data: dict) -> None:
    """Queue one delivery per active endpoint. Committed with the caller's transaction."""
    endpoints = db.scalars(
        select(WebhookEndpoint).where(WebhookEndpoint.tenant_id == tenant_id, WebhookEndpoint.active.is_(True))
    ).all()
    for ep in endpoints:
        event_id = new_id("evt")
        payload = json.dumps({"id": event_id, "type": event_type, "created": utcnow().isoformat(), "data": data})
        db.add(WebhookDelivery(endpoint_id=ep.id, event_id=event_id, event_type=event_type, payload=payload))


def deliver_due(db: Session, client: httpx.Client | None = None, now: datetime | None = None) -> int:
    """Attempt every pending delivery that is due. Returns the number delivered."""
    now = now or utcnow()
    client = client or httpx.Client(timeout=10)
    delivered = 0
    due = db.scalars(select(WebhookDelivery).where(WebhookDelivery.status == "pending")).all()
    for d in due:
        if as_utc(d.next_attempt_at) > now:
            continue
        ep = db.get(WebhookEndpoint, d.endpoint_id)
        ts = int(time.time())
        try:
            resp = client.post(
                ep.url, content=d.payload,
                headers={"Content-Type": "application/json",
                         "X-TapPay-Signature": f"t={ts},v1={sign(ep.secret, ts, d.payload)}",
                         "X-TapPay-Event-Id": d.event_id},
            )
            ok = 200 <= resp.status_code < 300
            error = None if ok else f"http {resp.status_code}"
        except httpx.HTTPError as exc:
            ok, error = False, str(exc)[:250]
        d.attempts += 1
        if ok:
            d.status, d.last_error = "delivered", None
            delivered += 1
        else:
            d.last_error = error
            if now - as_utc(d.created_at) > MAX_AGE:
                d.status = "failed"
            else:
                d.next_attempt_at = now + min(timedelta(seconds=30 * 2 ** d.attempts), MAX_BACKOFF)
    db.commit()
    return delivered
