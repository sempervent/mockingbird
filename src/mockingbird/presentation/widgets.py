"""Reusable dashboard widgets with explicit freshness and privacy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mockingbird.capabilities.models import DataFreshness, PrivacyClass
from mockingbird.presentation.catalog import WIDGET_SIZES, WIDGET_TYPES


@dataclass(frozen=True, slots=True)
class WidgetDefinition:
    identifier: str
    title: str
    data_source: str
    refresh_seconds: float
    sizes: tuple[str, ...]
    privacy: PrivacyClass
    interactions: tuple[str, ...]
    widget_type: str = "status_list"
    source_application: str = "mockingbird"
    data_contract: str = "generic"
    voice_aliases: tuple[str, ...] = field(default_factory=tuple)
    detail_view: str = "HOME"
    supported_actions: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            "identifier": self.identifier,
            "title": self.title,
            "data_source": self.data_source,
            "refresh_seconds": self.refresh_seconds,
            "sizes": list(self.sizes),
            "privacy": self.privacy.value,
            "interactions": list(self.interactions),
            "widget_type": self.widget_type,
            "source_application": self.source_application,
            "data_contract": self.data_contract,
            "voice_aliases": list(self.voice_aliases),
            "detail_view": self.detail_view,
            "supported_actions": list(self.supported_actions),
        }


def _widget(
    identifier: str,
    title: str,
    source: str,
    refresh: float,
    sizes: tuple[str, ...],
    privacy: PrivacyClass,
    interactions: tuple[str, ...],
    *,
    widget_type: str,
    application: str,
    aliases: tuple[str, ...] = (),
    detail_view: str = "HOME",
    actions: tuple[str, ...] = (),
    contract: str = "generic",
) -> WidgetDefinition:
    return WidgetDefinition(
        identifier,
        title,
        source,
        refresh,
        sizes,
        privacy,
        interactions,
        widget_type=widget_type,
        source_application=application,
        data_contract=contract,
        voice_aliases=aliases or (title.lower(),),
        detail_view=detail_view,
        supported_actions=actions or interactions,
    )


WIDGETS = (
    _widget(
        "header",
        "Header",
        "runtime",
        1.0,
        ("full",),
        PrivacyClass.HOUSEHOLD,
        ("status",),
        widget_type="status_list",
        application="mockingbird",
    ),
    _widget(
        "weather",
        "Weather",
        "weather",
        900.0,
        ("medium", "large"),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="sensor_value",
        application="weather",
        aliases=("weather",),
        detail_view="WEATHER",
    ),
    _widget(
        "agenda",
        "Agenda",
        "calendar",
        300.0,
        ("medium", "large"),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="calendar_agenda",
        application="calendar",
        aliases=("agenda", "calendar"),
        detail_view="CALENDAR",
    ),
    _widget(
        "household",
        "Household",
        "chores",
        60.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="task_summary",
        application="mockingbird",
        detail_view="CHORES",
    ),
    _widget(
        "shopping",
        "Shopping",
        "shopping",
        30.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="task_summary",
        application="shopping",
        detail_view="SHOPPING",
    ),
    _widget(
        "notifications",
        "Notifications",
        "notifications",
        15.0,
        ("small", "medium"),
        PrivacyClass.HOUSEHOLD,
        ("read", "ack"),
        widget_type="notification_summary",
        application="mockingbird",
        detail_view="NOTIFICATIONS",
    ),
    _widget(
        "media",
        "Media",
        "media",
        10.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("control",),
        widget_type="media_playback",
        application="spotify",
        detail_view="MEDIA",
    ),
    _widget(
        "gamehendge",
        "Gamehendge",
        "gamehendge",
        30.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="availability_summary",
        application="prometheus",
        aliases=("gamehendge", "hosts"),
        detail_view="GAMEHENDGE",
    ),
    _widget(
        "voice",
        "Voice",
        "runtime",
        0.5,
        ("full",),
        PrivacyClass.HOUSEHOLD,
        ("listen",),
        widget_type="status_list",
        application="mockingbird",
    ),
    _widget(
        "inbox",
        "Inbox",
        "email",
        120.0,
        ("medium",),
        PrivacyClass.PERSONAL,
        ("show",),
        widget_type="notification_summary",
        application="email",
        detail_view="INBOX",
    ),
    _widget(
        "reminders",
        "Reminders",
        "reminders",
        30.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="task_summary",
        application="mockingbird",
        detail_view="REMINDERS",
    ),
    _widget(
        "tasks",
        "Tasks",
        "todoist",
        120.0,
        ("medium",),
        PrivacyClass.HOUSEHOLD,
        ("show",),
        widget_type="task_summary",
        application="todoist",
        detail_view="TASKS",
    ),
)


class WidgetRegistry:
    def __init__(self) -> None:
        self._widgets = {widget.identifier: widget for widget in WIDGETS}

    def register(self, widget: WidgetDefinition) -> None:
        if widget.widget_type not in WIDGET_TYPES and widget.widget_type != "status_list":
            raise ValueError(f"unknown widget type: {widget.widget_type}")
        self._widgets[widget.identifier] = widget

    def get(self, identifier: str) -> WidgetDefinition:
        return self._widgets[identifier]

    def resolve(self, name: str) -> WidgetDefinition | None:
        needle = name.strip().lower()
        if needle in self._widgets:
            return self._widgets[needle]
        for widget in self._widgets.values():
            aliases = {widget.identifier, widget.title.lower(), *widget.voice_aliases}
            if needle in aliases:
                return widget
        return None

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
        size: str = "standard",
        last_success_at: str | None = None,
    ) -> dict[str, Any]:
        widget = self._widgets[identifier]
        state = freshness
        data = payload or {}
        if error:
            state = DataFreshness.ERROR.value
        elif freshness == DataFreshness.LOADING.value:
            state = DataFreshness.LOADING.value
        elif freshness == DataFreshness.UNAVAILABLE.value:
            state = DataFreshness.UNAVAILABLE.value
        elif not data:
            state = (
                DataFreshness.EMPTY.value if freshness != DataFreshness.LOADING.value else freshness
            )
        visible = True
        if widget.privacy == PrivacyClass.PERSONAL and privacy_mode == "household":
            visible = False
            data = {"summary": "Private content is hidden on the shared display."}
        if widget.privacy == PrivacyClass.OPERATOR and privacy_mode != "operator":
            visible = False
            data = {"summary": "Operator content is hidden on the shared display."}
        chosen_size = size if size in WIDGET_SIZES or size in widget.sizes else "standard"
        return {
            "id": widget.identifier,
            "title": widget.title,
            "type": widget.widget_type,
            "source_application": widget.source_application,
            "state": state,
            "freshness": freshness,
            "privacy": widget.privacy.value,
            "visible": visible,
            "data": data,
            "error": error,
            "simulated": freshness == DataFreshness.SIMULATED.value,
            "stale": freshness == DataFreshness.STALE.value,
            "size": chosen_size,
            "refresh_seconds": widget.refresh_seconds,
            "last_success_at": last_success_at,
            "supported_actions": list(widget.supported_actions),
            "voice_aliases": list(widget.voice_aliases),
            "detail_view": widget.detail_view,
            "data_contract": widget.data_contract,
        }
