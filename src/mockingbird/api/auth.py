"""Authentication helpers for read-only and privileged interfaces."""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import Header, HTTPException, Request

from mockingbird.config import Settings


class RateLimiter:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = max(1, per_minute)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > 60.0:
            hits.popleft()
        if len(hits) >= self.per_minute:
            return False
        hits.append(now)
        return True


def _token_matches(provided: str | None, expected: str | None) -> bool:
    if not expected:
        return False
    if not provided:
        return False
    return hmac.compare_digest(provided, expected)


def extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not value:
        return None
    return value.strip()


def is_localhost(request: Request) -> bool:
    client = request.client.host if request.client else ""
    return client in {"127.0.0.1", "::1", "localhost", "testclient"}


def require_read(settings: Settings) -> Callable[..., Awaitable[None]]:
    async def dependency(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        if is_localhost(request) and not settings.server.lan_exposure:
            return
        token = extract_bearer(authorization)
        if _token_matches(token, settings.server.read_token) or _token_matches(
            token, settings.server.admin_token
        ):
            return
        if (
            not settings.server.read_token
            and not settings.server.admin_token
            and is_localhost(request)
        ):
            return
        raise HTTPException(status_code=401, detail="read authentication required")

    return dependency


def require_admin(settings: Settings) -> Callable[..., Awaitable[None]]:
    async def dependency(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        token = extract_bearer(authorization)
        if _token_matches(token, settings.server.admin_token):
            return
        if (
            not settings.server.admin_token
            and is_localhost(request)
            and not settings.server.lan_exposure
        ):
            return
        raise HTTPException(status_code=401, detail="administrative authentication required")

    return dependency
