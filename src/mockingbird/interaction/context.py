"""Expiring conversational context. Context is never authorization."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConversationContext:
    current_view: str = "HOME"
    selected_date: str | None = None
    selected_location: str = "home"
    selected_list: str = "Household"
    selected_task: str | None = None
    selected_calendar: str = "household"
    selected_media_device: str | None = None
    pending_confirmation: str | None = None
    pending_capability: str | None = None
    pending_arguments: dict[str, Any] = field(default_factory=dict)
    updated_at: float = field(default_factory=time.monotonic)
    ttl_seconds: float = 300.0

    def touch(self) -> None:
        self.updated_at = time.monotonic()

    def expired(self, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        return current - self.updated_at > self.ttl_seconds

    def expire_if_needed(self, now: float | None = None) -> bool:
        if not self.expired(now):
            return False
        self.current_view = "HOME"
        self.selected_date = None
        self.selected_task = None
        self.pending_confirmation = None
        self.pending_capability = None
        self.pending_arguments = {}
        self.touch()
        return True

    def as_dict(self) -> dict[str, Any]:
        return {
            "current_view": self.current_view,
            "selected_date": self.selected_date,
            "selected_location": self.selected_location,
            "selected_list": self.selected_list,
            "selected_task": self.selected_task,
            "selected_calendar": self.selected_calendar,
            "selected_media_device": self.selected_media_device,
            "pending_confirmation": self.pending_confirmation,
            "ttl_seconds": self.ttl_seconds,
        }
