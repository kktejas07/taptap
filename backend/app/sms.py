"""Outbound SMS through a generic HTTPS gateway (TAPPAY_SMS_URL). Not tied to a vendor: it posts {to, from, text} with a
bearer key, so a small gateway or an adapter in front of your SMS provider will do. Not yet run against a real provider."""
from __future__ import annotations

import re

import httpx

from .config import get_settings

PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")


class SmsError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def is_phone(value: str) -> bool:
    return bool(PHONE_RE.match(value))


def send_sms(to: str, text: str, client: httpx.Client | None = None) -> None:
    s = get_settings()
    if not (s.sms_url and s.sms_api_key):
        raise SmsError("sms_not_configured", "SMS is not set up on this server")
    if not is_phone(to):
        raise SmsError("invalid_phone", "That phone number does not look right")
    try:
        r = (client or httpx.Client(timeout=15)).post(s.sms_url, json={"to": to, "from": s.sms_from, "text": text},
                                                      headers={"Authorization": f"Bearer {s.sms_api_key}"})
    except httpx.HTTPError as exc:
        raise SmsError("sms_unreachable", "Could not reach the SMS service") from exc
    if r.status_code >= 300:
        raise SmsError("sms_failed", f"SMS service answered {r.status_code}")
