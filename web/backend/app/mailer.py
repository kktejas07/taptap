"""Outbound email through a Postal server (https://docs.postalserver.io), used for receipts.

POST {postal_url}/api/v1/send/message with the X-Server-API-Key header. The key and the from-address come from
settings (TAPPAY_POSTAL_*), never from code. The from-address must be on a domain that is verified in Postal.
Written from Postal's documented API; not yet run against a real Postal server.
"""
from __future__ import annotations

import re

import httpx

from .config import get_settings

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")


class MailError(Exception):
    """Email could not be sent. `code` is safe to show; details stay in the message."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def is_email(value: str) -> bool:
    return bool(EMAIL_RE.match(value)) and "\n" not in value and "\r" not in value


def send_email(to: str, subject: str, text: str, html_body: str, client: httpx.Client | None = None) -> str:
    """Send one email. Returns Postal's message id (may be empty)."""
    s = get_settings()
    if not (s.postal_url and s.postal_api_key and s.postal_from):
        raise MailError("email_not_configured", "Email is not set up on this server")
    if not is_email(to):
        raise MailError("invalid_email", "That email address does not look right")
    sender = f"{s.postal_from_name} <{s.postal_from}>" if s.postal_from_name else s.postal_from
    payload = {"to": [to], "from": sender, "subject": subject[:200], "plain_body": text, "html_body": html_body}
    try:
        resp = (client or httpx.Client(timeout=15)).post(
            s.postal_url.rstrip("/") + "/api/v1/send/message", json=payload,
            headers={"X-Server-API-Key": s.postal_api_key})
    except httpx.HTTPError as exc:
        raise MailError("email_failed", f"mail server unreachable: {exc}") from exc
    body = resp.json() if resp.content else {}
    if resp.status_code >= 400 or body.get("status") != "success":
        detail = (body.get("data") or {}).get("message") or body.get("status") or resp.status_code
        raise MailError("email_failed", f"mail server refused the message: {detail}")
    return str((body.get("data") or {}).get("message_id") or "")
