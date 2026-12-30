"""Authentication helpers for read-only and privileged interfaces."""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import Header, HTTPException, Request

from mockingbird.api.session import SESSION_COOKIE, BrowserSession, SessionStore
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


def token_matches(provided: str | None, expected: str | None) -> bool:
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


def session_from_request(request: Request, store: SessionStore | None) -> BrowserSession | None:
    if store is None:
        return None
    return store.get(request.cookies.get(SESSION_COOKIE))


def require_read(
    settings: Settings, sessions: SessionStore | None = None
) -> Callable[..., Awaitable[None]]:
    async def dependency(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        if is_localhost(request) and not settings.server.lan_exposure:
            return
        token = extract_bearer(authorization)
        if token_matches(token, settings.server.read_token) or token_matches(
            token, settings.server.admin_token
        ):
            return
        session = session_from_request(request, sessions)
        if session is not None:
            return
        if (
            not settings.server.read_token
            and not settings.server.admin_token
            and is_localhost(request)
        ):
            return
        raise HTTPException(status_code=401, detail="read authentication required")

    return dependency


def require_admin(
    settings: Settings,
    sessions: SessionStore | None = None,
) -> Callable[..., Awaitable[None]]:
    async def dependency(
        request: Request,
        authorization: str | None = Header(default=None),
        x_csrf_token: str | None = Header(default=None),
    ) -> None:
        token = extract_bearer(authorization)
        if token_matches(token, settings.server.admin_token):
            return
        session = session_from_request(request, sessions)
        if session is not None and session.role == "admin":
            mutating = request.method in {"POST", "PUT", "PATCH", "DELETE"}
            csrf_missing = sessions is None or not sessions.csrf_ok(session, x_csrf_token)
            if mutating and csrf_missing:
                raise HTTPException(status_code=403, detail="CSRF token required")
            return
        if (
            not settings.server.admin_token
            and is_localhost(request)
            and not settings.server.lan_exposure
        ):
            return
        raise HTTPException(status_code=401, detail="administrative authentication required")

    return dependency


def operator_authenticated(
    request: Request, settings: Settings, sessions: SessionStore | None
) -> bool:
    token = extract_bearer(request.headers.get("authorization"))
    if token_matches(token, settings.server.admin_token):
        return True
    session = session_from_request(request, sessions)
    if session is not None and session.role == "admin":
        return True
    return bool(
        not settings.server.admin_token
        and is_localhost(request)
        and not settings.server.lan_exposure
    )
