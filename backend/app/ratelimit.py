"""In-memory rate limits. One API instance runs (see the README), so counts live in this process and start
again at zero after a restart. With more than one instance, move the counts to a shared store such as Redis.

Two layers:
  RateLimitMiddleware  a ceiling on all requests, per key and per address, so one client cannot swamp the API
  rate_limit / pin_guard  small limits on the calls worth guessing at: sign-in codes, join codes, PINs
"""
from __future__ import annotations

import hashlib
import ipaddress
import math
import threading
import time
from collections import deque
from contextlib import contextmanager

from fastapi import Request
from starlette.responses import JSONResponse

from .config import get_settings
from .errors import ApiError

SWEEP_SECONDS = 60


class Limiter:
    """Sliding window: at most `limit` hits per key in the last `per_seconds`. Safe to call from many threads."""

    def __init__(self) -> None:
        self._hits: dict[str, tuple[float, deque[float]]] = {}
        self._lock = threading.Lock()
        self._swept = time.monotonic()

    def hit(self, key: str, limit: int, per_seconds: float) -> int:
        """Count one try. Returns 0 when allowed, otherwise the seconds to wait. A refused try is not counted."""
        now = time.monotonic()
        with self._lock:
            if now - self._swept > SWEEP_SECONDS:  # forget idle clients, so memory does not grow for ever
                self._swept = now
                self._hits = {k: v for k, v in self._hits.items() if v[1] and now - v[1][-1] <= v[0]}
            _, q = self._hits.setdefault(key, (per_seconds, deque()))
            while q and now - q[0] > per_seconds:
                q.popleft()
            if len(q) >= limit:
                return max(1, math.ceil(per_seconds - (now - q[0])))
            q.append(now)
            return 0

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = Limiter()


def client_address(client: tuple[str, int] | None) -> str:
    """The caller's address. One IPv6 customer owns a whole /64, so all of it counts as one address."""
    host = client[0] if client else "unknown"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else host


def _refuse(wait: int, message: str) -> ApiError:
    return ApiError(429, "too_many_requests", message, headers={"Retry-After": str(wait)})


def rate_limit(request: Request, bucket: str, limit: int, per_seconds: int) -> None:
    """Limit one kind of call per client address."""
    rate_limit_key(f"{bucket}:{client_address(request.client)}", limit, per_seconds)


def rate_limit_key(key: str, limit: int, per_seconds: int) -> None:
    wait = limiter.hit(key, limit, per_seconds)
    if wait:
        raise _refuse(wait, "Too many tries. Wait a minute and try again.")


PIN_TRIES, PIN_WINDOW = 5, 15 * 60


@contextmanager
def pin_guard(user_id: str):
    """Wrap an owner PIN check. Five wrong PINs lock PIN checks for that owner for up to 15 minutes; a right one
    starts the count again. The try is counted before the check, so parallel guesses cannot slip through."""
    key = f"pin:{user_id}"
    wait = limiter.hit(key, PIN_TRIES, PIN_WINDOW)
    if wait:
        raise _refuse(wait, f"Too many wrong PINs. Try again in {math.ceil(wait / 60)} min.")
    yield
    limiter.clear(key)


class RateLimitMiddleware:
    """Ceiling on all requests. Provider webhooks are never refused: losing one could lose a payment update."""

    EXEMPT = ("/health", "/v1/providers/")

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"].startswith(self.EXEMPT):
            return await self.app(scope, receive, send)
        settings, wait = get_settings(), 0
        if settings.rate_limit_per_address:
            wait = limiter.hit(f"all:{client_address(scope.get('client'))}", settings.rate_limit_per_address, 60)
        credential = dict(scope["headers"]).get(b"authorization")
        if not wait and credential and settings.rate_limit_per_key:
            wait = limiter.hit("key:" + hashlib.sha256(credential).hexdigest(), settings.rate_limit_per_key, 60)
        if wait:
            response = JSONResponse({"error": {"code": "too_many_requests", "message": "Too many requests. Wait a minute and try again."}},
                                    status_code=429, headers={"Retry-After": str(wait)})
            return await response(scope, receive, send)
        await self.app(scope, receive, send)
