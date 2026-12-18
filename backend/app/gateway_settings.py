"""Superadmin-managed gateway configuration (Razorpay/Stripe keys from the Gateways screen).

Precedence: a value saved in the Gateways screen wins over the server environment variable of the same
name; saving an empty value deletes the saved override and falls back to the environment. Saved values are
Fernet-encrypted at rest (TAPPAY_SETTINGS_ENCRYPTION_KEY) and are never returned by the API — the admin
endpoints only report masked previews and which source each value came from.

The decrypted values are cached in-process (loaded at startup, refreshed on every save) because the
provider adapters are built without a database session. Saving also drops the cached adapter instances
in the registry so the next payment uses the new keys.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .config import get_settings
from .models import PlatformSetting

# setting key -> (environment attribute, is_secret)
FIELDS = {
    "razorpay_key_id": ("razorpay_key_id", False),
    "razorpay_key_secret": ("razorpay_key_secret", True),
    "razorpay_webhook_secret": ("razorpay_webhook_secret", True),
    "razorpay_pos_enabled": ("razorpay_pos_enabled", False),
    "razorpay_pos_device_id": ("razorpay_pos_device_id", False),
    "razorpay_pos_store_id": ("razorpay_pos_store_id", False),
    "stripe_secret_key": ("stripe_secret_key", True),
    "stripe_webhook_secret": ("stripe_webhook_secret", True),
    "email_alerts_enabled": ("email_alerts_enabled", False),
    "sms_alerts_enabled": ("sms_alerts_enabled", False),
    "whatsapp_alerts_enabled": ("whatsapp_alerts_enabled", False),
    "push_alerts_enabled": ("push_alerts_enabled", False),
}

BOOL_KEYS = {"razorpay_pos_enabled", "email_alerts_enabled", "sms_alerts_enabled",
             "whatsapp_alerts_enabled", "push_alerts_enabled"}

_cache: dict[str, str] = {}


def _fernet():
    key = get_settings().settings_encryption_key
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet

        return Fernet(key.encode())
    except Exception:  # unusable key material: treat as not configured rather than crash payments
        return None


def encryption_ready() -> bool:
    return _fernet() is not None


def load(db: Session) -> dict[str, str]:
    """(Re)load decrypted overrides from the database into the in-process cache."""
    f = _fernet()
    _cache.clear()
    if f is None:
        return {}
    for row in db.query(PlatformSetting).all():
        if row.key in FIELDS:
            try:
                _cache[row.key] = f.decrypt(row.value.encode()).decode()
            except Exception:  # a row encrypted under a different key: ignore it, env still applies
                continue
    return dict(_cache)


def save(db: Session, values: dict[str, str | None], updated_by: str) -> None:
    """Store (or, for empty/None, delete) overrides. Caller commits and refreshes the adapter cache."""
    f = _fernet()
    if f is None:
        raise ValueError("settings_encryption_not_configured")
    for key, value in values.items():
        if key not in FIELDS:
            continue
        row = db.get(PlatformSetting, key)
        if value is None or value == "":
            if row:
                db.delete(row)
            _cache.pop(key, None)
        else:
            enc = f.encrypt(value.encode()).decode()
            if row:
                row.value, row.updated_by = enc, updated_by
            else:
                db.add(PlatformSetting(key=key, value=enc, updated_by=updated_by))
            _cache[key] = value


def effective() -> dict:
    """Current gateway values: saved override wins, then the environment. Booleans are parsed."""
    s = get_settings()
    out: dict = {}
    for key, (attr, _secret) in FIELDS.items():
        raw = _cache.get(key, getattr(s, attr))
        out[key] = (str(raw).lower() in ("1", "true", "yes")) if key in BOOL_KEYS and not isinstance(raw, bool) else raw
        out[key + ":source"] = "settings" if key in _cache else "environment"
    return out


def preview(value: str) -> str:
    """'rzp_test_1abc…wxyz' style mask: prefix words plus the last 4 characters, never the middle."""
    if not value:
        return ""
    head = "_".join(value.split("_")[:2])
    return f"{head}…{value[-4:]}" if len(value) > 12 else "••••"
