"""API keys. Raw keys are shown once; only SHA-256 hashes are stored.

  secret scope  server-to-server, full access to the tenant's merchants
  owner scope   a signed-in shop owner (email code). Same reach as a secret key inside their own tenant, but it
                expires and can be signed out.
  device scope  bound to one merchant, expires, can only create/read/cancel payments and fetch
                terminal connection tokens. This is what a phone holds.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .errors import ApiError
from .models import ApiKey, Merchant, Tenant, as_utc, utcnow


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_key(db: Session, tenant_id: str, scope: str = "secret", mode: str = "test",
              merchant_id: str | None = None, ttl: timedelta | None = None, label: str | None = None,
              user_id: str | None = None) -> str:
    prefix = {"secret": "sk", "device": "dk", "owner": "ok"}[scope]
    raw = f"{prefix}_{mode}_{secrets.token_urlsafe(32)}"
    db.add(ApiKey(tenant_id=tenant_id, key_hash=hash_key(raw), scope=scope, mode=mode, merchant_id=merchant_id,
                  expires_at=utcnow() + ttl if ttl else None, label=label, user_id=user_id))
    return raw


@dataclass
class Principal:
    tenant: Tenant
    key: ApiKey

    @property
    def is_device(self) -> bool:
        return self.key.scope == "device"

    @property
    def is_owner(self) -> bool:
        return self.key.scope == "owner"


def require_principal(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "unauthorized", "Send an Authorization: Bearer <key> header")
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(authorization[7:].strip())))
    if not key or key.revoked or (key.expires_at and as_utc(key.expires_at) < utcnow()):
        raise ApiError(401, "unauthorized", "Invalid, revoked or expired key")
    return Principal(db.get(Tenant, key.tenant_id), key)


def require_secret(principal: Principal = Depends(require_principal)) -> Principal:
    if principal.is_device:
        raise ApiError(403, "forbidden", "This endpoint needs a secret key")
    return principal


def merchant_for(db: Session, principal: Principal, merchant_id: str) -> Merchant:
    merchant = db.get(Merchant, merchant_id)
    if not merchant or merchant.tenant_id != principal.tenant.id:
        raise ApiError(404, "not_found", "Merchant not found")
    if principal.is_device and principal.key.merchant_id != merchant.id:
        raise ApiError(403, "forbidden", "This device key belongs to another merchant")
    return merchant
