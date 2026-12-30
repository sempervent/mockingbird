"""Reusable dashboard widgets with explicit freshness and privacy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mockingbird.capabilities.models import DataFreshness, PrivacyClass


@dataclass(frozen=True, slots=True)
class WidgetDefinition:
    identifier: str
    title: str
    data_source: str
    refresh_seconds: float
    sizes: tuple[str, ...]
    privacy: PrivacyClass
    interactions: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "identifier": self.identifier,
            "title": self.title,
            "data_source": self.data_source,
            "refresh_seconds": self.refresh_seconds,
            "sizes": list(self.sizes),
            "privacy": self.privacy.value,
            "interactions": list(self.interactions),
        }


WIDGETS = (
    WidgetDefinition(
        "header", "Header", "runtime", 1.0, ("full",), PrivacyClass.HOUSEHOLD, ("status",)
    ),
    WidgetDefinition(
        "weather",
        "Weather",
        "weather",
        900.0,
        ("medium", "large"),
        PrivacyClass.HOUSEHOLD,
        ("show",),
    ),
    WidgetDefinition(
        "agenda",
        "Agenda",
        "calendar",
        300.0,
        ("medium", "large"),
        PrivacyClass.HOUSEHOLD,
        ("show",),
    ),
    WidgetDefinition(
        "household", "Household", "chores", 60.0, ("medium",), PrivacyClass.HOUSEHOLD, ("show",)
    ),
    WidgetDefinition(
        "shopping", "Shopping", "shopping", 30.0, ("medium",), PrivacyClass.HOUSEHOLD, ("show",)
    ),
    WidgetDefinition(
        "notifications",
        "Notifications",
        "notifications",
        15.0,
        ("small", "medium"),
        PrivacyClass.HOUSEHOLD,
        ("read", "ack"),
    ),
    WidgetDefinition(
        "media", "Media", "media", 10.0, ("medium",), PrivacyClass.HOUSEHOLD, ("control",)
    ),
    WidgetDefinition(
        "gamehendge",
        "Gamehendge",
        "gamehendge",
        30.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("show",),
    ),
    WidgetDefinition(
        "voice", "Voice", "runtime", 0.5, ("full",), PrivacyClass.HOUSEHOLD, ("listen",)
    ),
    WidgetDefinition(
        "inbox", "Inbox", "email", 120.0, ("medium",), PrivacyClass.PERSONAL, ("show",)
    ),
    WidgetDefinition(
        "reminders", "Reminders", "reminders", 30.0, ("medium",), PrivacyClass.HOUSEHOLD, ("show",)
    ),
    WidgetDefinition(
        "tasks", "Tasks", "todoist", 120.0, ("medium",), PrivacyClass.HOUSEHOLD, ("show",)
    ),
)


class WidgetRegistry:
    def __init__(self) -> None:
        self._widgets = {widget.identifier: widget for widget in WIDGETS}

    def list_widgets(self) -> list[dict[str, Any]]:
        return [widget.as_dict() for widget in self._widgets.values()]

    def render(
        self,
        identifier: str,
        payload: dict[str, Any] | None,
        *,
        freshness: str,
        privacy_mode: str,
        error: str | None = None,
    ) -> dict[str, Any]:
        widget = self._widgets[identifier]
        state = freshness
        data = payload or {}
        if error:
            state = DataFreshness.ERROR.value
        elif not data:
            state = (
                DataFreshness.EMPTY.value if freshness != DataFreshness.LOADING.value else freshness
            )
        visible = True
        if widget.privacy == PrivacyClass.PERSONAL and privacy_mode == "household":
            visible = False
            data = {"summary": "Private content is hidden on the shared display."}
        return {
            "id": widget.identifier,
            "title": widget.title,
            "state": state,
            "freshness": freshness,
            "privacy": widget.privacy.value,
            "visible": visible,
            "data": data,
            "error": error,
            "simulated": freshness == DataFreshness.SIMULATED.value,
            "stale": freshness == DataFreshness.STALE.value,
        }
