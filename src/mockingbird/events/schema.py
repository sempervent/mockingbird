"""Validated notification events."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

Priority = Literal["low", "normal", "high", "urgent"]


class NotificationEvent(BaseModel):
    source: str = Field(min_length=1, max_length=64)
    type: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=500)
    priority: Priority = "normal"
    event_id: str = Field(default_factory=lambda: uuid4().hex[:12])
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    dedupe_key: str | None = None

    @field_validator("source", "type", "title", "message")
    @classmethod
    def _no_control(cls, value: str) -> str:
        cleaned = "".join(ch for ch in value if ch.isprintable())
        if not cleaned.strip():
            raise ValueError("event fields must contain printable text")
        return cleaned.strip()

    def key(self) -> str:
        return self.dedupe_key or f"{self.source}:{self.type}:{self.title}"
