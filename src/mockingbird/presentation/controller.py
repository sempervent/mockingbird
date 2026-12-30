"""Centralized presentation state for the household display."""

from __future__ import annotations

import json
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
    "APPLICATIONS",
    "LAUNCHER",
    "INTEGRATIONS",
    "HOST",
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
        "widgets": [
            "header",
            "gamehendge",
            "infra-hosts",
            "infra-alerts",
            "notifications",
            "voice",
        ],
        "privacy": "household",
    },
    "ai_operations": {
        "widgets": [
            "header",
            "auditus-status",
            "ollama-status",
            "mockingbird-voice",
            "hailo-status",
            "voice",
        ],
        "privacy": "household",
    },
    "media": {
        "widgets": ["header", "media", "plex-launcher", "jellyfin-launcher", "voice"],
        "privacy": "household",
    },
    "homestead": {
        "widgets": ["header", "weather", "hass-rooms", "household", "agenda", "voice"],
        "privacy": "household",
    },
    "evening": {
        "widgets": ["header", "weather", "agenda", "reminders", "media", "voice"],
        "privacy": "household",
    },
    "diagnostics": {
        "widgets": [
            "header",
            "mockingbird-health",
            "infra-hosts",
            "auditus-status",
            "ollama-status",
            "voice",
        ],
        "privacy": "household",
    },
}

SAFE_REFRESH_MIN = 5.0
SAFE_REFRESH_MAX = 3600.0


@dataclass
class PresentationState:
    view: str = "HOME"
    previous_view: str = "HOME"
    overlay: str | None = None
    profile: str = "household"
    default_profile: str = "household"
    selected_date: str | None = None
    selected_location: str = "home"
    selected_list: str = "Household"
    selected_task: str | None = None
    selected_calendar: str = "household"
    selected_media_device: str | None = None
    selected_application: str | None = None
    selected_host: str | None = None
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
    widget_sizes: dict[str, str] = field(default_factory=dict)
    refresh_overrides: dict[str, float] = field(default_factory=dict)
    fullscreen: bool = False
    launcher_url: str | None = None
    temporary_profile: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "view": self.view,
            "previous_view": self.previous_view,
            "overlay": self.overlay,
            "profile": self.profile,
            "default_profile": self.default_profile,
            "selected_date": self.selected_date,
            "selected_location": self.selected_location,
            "selected_list": self.selected_list,
            "selected_task": self.selected_task,
            "selected_calendar": self.selected_calendar,
            "selected_media_device": self.selected_media_device,
            "selected_application": self.selected_application,
            "selected_host": self.selected_host,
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
            "widget_sizes": dict(self.widget_sizes),
            "refresh_overrides": dict(self.refresh_overrides),
            "fullscreen": self.fullscreen,
            "launcher_url": self.launcher_url,
            "temporary_profile": self.temporary_profile,
        }


class PresentationController:
    def __init__(self, *, return_home_seconds: float = 120.0, store: Any | None = None) -> None:
        self.state = PresentationState(return_home_seconds=return_home_seconds)
        self.store = store
        self.custom_profiles: dict[str, dict[str, Any]] = {}
        profile = PROFILES[self.state.profile]
        self.state.widget_order = list(profile["widgets"])
        self._load_preferences()

    def profiles(self) -> dict[str, dict[str, Any]]:
        merged = {name: dict(value) for name, value in PROFILES.items()}
        merged.update(self.custom_profiles)
        return merged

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
        self.state.fullscreen = False
        self.state.launcher_url = None
        self.state.selected_application = None
        return self.show("HOME")

    def back(self) -> PresentationState:
        if self.state.fullscreen or self.state.launcher_url:
            return self.home()
        return self.show(self.state.previous_view or "HOME")

    def set_profile(self, profile: str, *, temporary: bool = False) -> PresentationState:
        catalog = self.profiles()
        if profile not in catalog:
            raise ValueError(f"unknown profile: {profile}")
        self.state.profile = profile
        self.state.widget_order = list(catalog[profile]["widgets"])
        self.state.hidden_widgets = []
        self.state.temporary_profile = temporary
        self.state.last_interaction = time.monotonic()
        if not temporary:
            self._save_preferences()
        return self.state

    def set_default_profile(self, profile: str) -> PresentationState:
        if profile not in self.profiles():
            raise ValueError(f"unknown profile: {profile}")
        self.state.default_profile = profile
        self._save_preferences()
        return self.state

    def restore_defaults(self) -> PresentationState:
        self.state.temporary_profile = False
        self.state.default_profile = "household"
        self.state.widget_sizes = {}
        self.state.refresh_overrides = {}
        self.set_profile(self.state.default_profile)
        return self.home()

    def add_widget(self, identifier: str) -> PresentationState:
        if identifier not in self.state.widget_order:
            self.state.widget_order.append(identifier)
        if identifier in self.state.hidden_widgets:
            self.state.hidden_widgets.remove(identifier)
        self._save_preferences()
        return self.state

    def remove_widget(self, identifier: str) -> PresentationState:
        self.state.widget_order = [item for item in self.state.widget_order if item != identifier]
        self._save_preferences()
        return self.state

    def hide_widget(self, identifier: str) -> PresentationState:
        if identifier not in self.state.hidden_widgets:
            self.state.hidden_widgets.append(identifier)
        self._save_preferences()
        return self.state

    def reorder_widget(self, identifier: str, index: int) -> PresentationState:
        order = [item for item in self.state.widget_order if item != identifier]
        index = max(0, min(index, len(order)))
        order.insert(index, identifier)
        self.state.widget_order = order
        self._save_preferences()
        return self.state

    def resize_widget(self, identifier: str, size: str) -> PresentationState:
        if size not in {"compact", "standard", "expanded", "small", "medium", "large", "full"}:
            raise ValueError(f"unsupported widget size: {size}")
        self.state.widget_sizes[identifier] = size
        self._save_preferences()
        return self.state

    def set_refresh(self, identifier: str, seconds: float) -> PresentationState:
        bounded = max(SAFE_REFRESH_MIN, min(SAFE_REFRESH_MAX, float(seconds)))
        self.state.refresh_overrides[identifier] = bounded
        self._save_preferences()
        return self.state

    def open_application(self, identifier: str, url: str | None, *, fullscreen: bool) -> None:
        self.state.selected_application = identifier
        self.state.launcher_url = url
        self.state.fullscreen = fullscreen
        self.show("LAUNCHER", persist=True)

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
            self.state.fullscreen = False
            self.state.launcher_url = None
        return self.state

    def privacy_mode(self, *, operator_authenticated: bool) -> str:
        catalog = self.profiles()
        profile_privacy = catalog.get(self.state.profile, {}).get("privacy", "household")
        if profile_privacy == "personal" and not operator_authenticated:
            return "household"
        return str(profile_privacy)

    def visible_widgets(self) -> list[str]:
        hidden = set(self.state.hidden_widgets)
        return [name for name in self.state.widget_order if name not in hidden]

    def _save_preferences(self) -> None:
        if self.store is None or self.state.temporary_profile:
            return
        payload = {
            "profile": self.state.profile,
            "default_profile": self.state.default_profile,
            "widget_order": self.state.widget_order,
            "hidden_widgets": self.state.hidden_widgets,
            "widget_sizes": self.state.widget_sizes,
            "refresh_overrides": self.state.refresh_overrides,
            "custom_profiles": self.custom_profiles,
        }
        self.store.set_preference("dashboard", json.dumps(payload))

    def _load_preferences(self) -> None:
        if self.store is None:
            return
        raw = self.store.get_preference("dashboard")
        if not raw:
            return
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return
        custom = payload.get("custom_profiles") or {}
        if isinstance(custom, dict):
            self.custom_profiles = custom
        profile = str(payload.get("profile") or self.state.profile)
        if profile in self.profiles():
            self.state.profile = profile
            self.state.widget_order = list(
                payload.get("widget_order") or self.profiles()[profile]["widgets"]
            )
        self.state.default_profile = str(payload.get("default_profile") or "household")
        hidden = payload.get("hidden_widgets") or []
        if isinstance(hidden, list):
            self.state.hidden_widgets = [str(item) for item in hidden]
        sizes = payload.get("widget_sizes") or {}
        if isinstance(sizes, dict):
            self.state.widget_sizes = {str(key): str(value) for key, value in sizes.items()}
        refresh = payload.get("refresh_overrides") or {}
        if isinstance(refresh, dict):
            self.state.refresh_overrides = {
                str(key): float(value) for key, value in refresh.items()
            }
