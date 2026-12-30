"""Centralized presentation state for the household display."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

VIEWS = (
    "HOME",
    "WEATHER",
    "CALENDAR",
    "TASKS",
    "CHORES",
    "SHOPPING",
    "REMINDERS",
    "INBOX",
    "NOTIFICATIONS",
    "MEDIA",
    "GAMEHENDGE",
    "KNOWLEDGE",
    "SETTINGS",
    "DIAGNOSTICS",
)

PROFILES = {
    "household": {
        "widgets": [
            "header",
            "weather",
            "agenda",
            "household",
            "shopping",
            "notifications",
            "media",
            "gamehendge",
            "voice",
        ],
        "privacy": "household",
    },
    "personal": {
        "widgets": [
            "header",
            "weather",
            "agenda",
            "household",
            "shopping",
            "notifications",
            "inbox",
            "voice",
        ],
        "privacy": "personal",
    },
    "infrastructure": {
        "widgets": ["header", "gamehendge", "notifications", "voice"],
        "privacy": "household",
    },
    "evening": {
        "widgets": ["header", "weather", "agenda", "reminders", "media", "voice"],
        "privacy": "household",
    },
}


@dataclass
class PresentationState:
    view: str = "HOME"
    previous_view: str = "HOME"
    overlay: str | None = None
    profile: str = "household"
    selected_date: str | None = None
    selected_location: str = "home"
    selected_list: str = "Household"
    selected_task: str | None = None
    selected_calendar: str = "household"
    selected_media_device: str | None = None
    appearance: str = "night"
    reduced_motion: bool = False
    text_scale: float = 1.0
    brightness: float = 1.0
    quiet_mode: bool = False
    quiet_until: float | None = None
    persistent_view: bool = False
    return_home_seconds: float = 120.0
    last_interaction: float = field(default_factory=time.monotonic)
    widget_order: list[str] = field(default_factory=list)
    hidden_widgets: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "view": self.view,
            "previous_view": self.previous_view,
            "overlay": self.overlay,
            "profile": self.profile,
            "selected_date": self.selected_date,
            "selected_location": self.selected_location,
            "selected_list": self.selected_list,
            "selected_task": self.selected_task,
            "selected_calendar": self.selected_calendar,
            "selected_media_device": self.selected_media_device,
            "appearance": self.appearance,
            "reduced_motion": self.reduced_motion,
            "text_scale": self.text_scale,
            "brightness": self.brightness,
            "quiet_mode": self.quiet_mode,
            "quiet_until": self.quiet_until,
            "persistent_view": self.persistent_view,
            "return_home_seconds": self.return_home_seconds,
            "widget_order": list(self.widget_order),
            "hidden_widgets": list(self.hidden_widgets),
        }


class PresentationController:
    def __init__(self, *, return_home_seconds: float = 120.0) -> None:
        self.state = PresentationState(return_home_seconds=return_home_seconds)
        profile = PROFILES[self.state.profile]
        self.state.widget_order = list(profile["widgets"])

    def show(
        self,
        view: str,
        *,
        persist: bool = False,
        overlay: str | None = None,
        selected_date: str | None = None,
    ) -> PresentationState:
        target = view.upper()
        if target not in VIEWS:
            raise ValueError(f"unknown view: {view}")
        if target != self.state.view:
            self.state.previous_view = self.state.view
        self.state.view = target
        self.state.overlay = overlay
        self.state.persistent_view = persist
        if selected_date is not None:
            self.state.selected_date = selected_date
        self.state.last_interaction = time.monotonic()
        return self.state

    def home(self) -> PresentationState:
        return self.show("HOME")

    def back(self) -> PresentationState:
        return self.show(self.state.previous_view or "HOME")

    def set_profile(self, profile: str) -> PresentationState:
        if profile not in PROFILES:
            raise ValueError(f"unknown profile: {profile}")
        self.state.profile = profile
        self.state.widget_order = list(PROFILES[profile]["widgets"])
        self.state.last_interaction = time.monotonic()
        return self.state

    def set_location(self, location: str) -> PresentationState:
        self.state.selected_location = location
        self.state.last_interaction = time.monotonic()
        return self.state

    def set_list(self, list_name: str) -> PresentationState:
        self.state.selected_list = list_name
        self.state.last_interaction = time.monotonic()
        return self.state

    def set_quiet(self, enabled: bool, until: float | None = None) -> PresentationState:
        self.state.quiet_mode = enabled
        self.state.quiet_until = until
        return self.state

    def dim(self, brightness: float) -> PresentationState:
        self.state.brightness = max(0.2, min(1.0, brightness))
        return self.state

    def tick(self, now: float | None = None) -> PresentationState:
        current = time.monotonic() if now is None else now
        if self.state.quiet_until is not None and current >= self.state.quiet_until:
            self.state.quiet_mode = False
            self.state.quiet_until = None
        if (
            not self.state.persistent_view
            and self.state.view != "HOME"
            and current - self.state.last_interaction >= self.state.return_home_seconds
        ):
            self.state.previous_view = self.state.view
            self.state.view = "HOME"
            self.state.overlay = None
        return self.state

    def privacy_mode(self, *, operator_authenticated: bool) -> str:
        profile_privacy = PROFILES[self.state.profile]["privacy"]
        if profile_privacy == "personal" and not operator_authenticated:
            return "household"
        return str(profile_privacy)

    def visible_widgets(self) -> list[str]:
        hidden = set(self.state.hidden_widgets)
        return [name for name in self.state.widget_order if name not in hidden]
