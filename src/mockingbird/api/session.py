"""Same-origin browser sessions and CSRF protection."""

from __future__ import annotations

import hmac
import secrets
import time
from dataclasses import dataclass

SESSION_COOKIE = "mb_session"
CSRF_HEADER = "x-csrf-token"


@dataclass
class BrowserSession:
    session_id: str
    csrf_token: str
    role: str
    expires_at: float


class SessionStore:
    def __init__(self, ttl_seconds: float = 43200.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._sessions: dict[str, BrowserSession] = {}

    def create(self, role: str) -> BrowserSession:
        session = BrowserSession(
            session_id=secrets.token_urlsafe(24),
            csrf_token=secrets.token_urlsafe(24),
            role=role,
            expires_at=time.time() + self.ttl_seconds,
        )
        self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str | None) -> BrowserSession | None:
        if not session_id:
            return None
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if session.expires_at < time.time():
            self._sessions.pop(session_id, None)
            return None
        return session

    def csrf_ok(self, session: BrowserSession, provided: str | None) -> bool:
        if not provided:
            return False
        return hmac.compare_digest(session.csrf_token, provided)
