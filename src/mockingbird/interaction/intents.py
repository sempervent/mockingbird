"""Deterministic household and navigation intents."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mockingbird.conversation.intent import parse_intent as parse_infrastructure_intent
from mockingbird.interaction.context import ConversationContext

LIST_ALIASES = {
    "costco": "Costco",
    "costco shopping": "Costco",
    "grocery": "Grocery",
    "grocery shopping": "Grocery",
    "household": "Household",
}


@dataclass(frozen=True, slots=True)
class ResolvedIntent:
    capability: str
    arguments: dict[str, Any] = field(default_factory=dict)
    spoken_cancel: bool = False
    confirmation: bool = False
    infrastructure: bool = False
    ambiguous: bool = False
    detail: str | None = None


def normalize(text: str) -> str:
    lowered = re.sub(r"[^a-z0-9\s'-]", " ", text.lower())
    return re.sub(r"\s+", " ", lowered).strip()


def resolve_intent(
    text: str,
    context: ConversationContext,
    *,
    timezone: str = "America/New_York",
) -> ResolvedIntent | None:
    context.expire_if_needed()
    lowered = normalize(text)
    if not lowered:
        return None
    if lowered in {"cancel", "cancel that", "never mind", "stop"}:
        return ResolvedIntent("presentation.cancel", spoken_cancel=True)
    if lowered in {"yes", "yeah", "confirm", "do it"}:
        return ResolvedIntent("presentation.confirm", confirmation=True)
    if lowered in {"go home", "home", "go back to the home screen", "show home", "back home"}:
        return ResolvedIntent("presentation.home")
    if lowered in {"return to mockingbird", "return to the household dashboard"}:
        return ResolvedIntent("launcher.return")
    if lowered in {"go back", "back"}:
        return ResolvedIntent("presentation.back")
    if "quiet mode" in lowered:
        disabled = any(token in lowered for token in ("disable", "off", "end quiet", "leave quiet"))
        return ResolvedIntent("presentation.quiet", {"enabled": not disabled})
    if lowered in {"dim the screen", "dim the display"}:
        return ResolvedIntent("presentation.dim", {"brightness": 0.4})
    view_map = {
        "show the calendar": ("presentation.show", {"view": "CALENDAR"}),
        "show calendar": ("presentation.show", {"view": "CALENDAR"}),
        "show today's calendar": ("calendar.show", {"date": "today"}),
        "show me today's calendar": ("calendar.show", {"date": "today"}),
        "show tomorrow's calendar": ("calendar.show", {"date": "tomorrow"}),
        "show the shopping list": ("shopping.show", {}),
        "show shopping list": ("shopping.show", {}),
        "open the shopping list": ("shopping.show", {}),
        "show chores": ("chores.show", {}),
        "what chores are outstanding": ("chores.list", {}),
        "show reminders": ("reminders.show", {}),
        "read the notifications": ("notifications.show", {}),
        "read my notifications": ("notifications.show", {}),
        "show notifications": ("notifications.show", {}),
        "show weather": ("weather.show", {}),
        "show the weather": ("weather.show", {}),
        "show the hourly forecast": ("weather.forecast", {"period": "hourly"}),
        "show gamehendge": ("dashboard.profile", {"profile": "infrastructure"}),
        "open the media dashboard": ("dashboard.profile", {"profile": "media"}),
        "show the media dashboard": ("dashboard.profile", {"profile": "media"}),
        "open the ai dashboard": ("dashboard.profile", {"profile": "ai_operations"}),
        "restore the default dashboard": ("dashboard.restore", {}),
        "which lights are on": ("hass.entities.list", {"domain": "light", "state": "on"}),
        "which gamehendge hosts are offline": ("infrastructure.offline", {}),
        "when was the last successful backup": ("infrastructure.backup", {}),
        "show the dns blocking statistics": ("applications.show", {"name": "pihole"}),
        "show the network dashboard": ("dashboard.profile", {"profile": "infrastructure"}),
        "show diagnostics": ("presentation.show", {"view": "DIAGNOSTICS"}),
        "show settings": ("presentation.show", {"view": "SETTINGS"}),
        "show media": ("media.show", {}),
        "show inbox": ("email.show", {}),
        "show tasks": ("todoist.tasks", {}),
        "pause the music": ("media.pause", {}),
        "pause music": ("media.pause", {}),
        "resume the music": ("media.resume", {}),
        "what is the weather today": ("weather.current", {}),
        "what's the weather today": ("weather.current", {}),
        "are there any weather alerts": ("weather.alerts", {}),
        "morning briefing": ("briefing.morning", {}),
        "evening briefing": ("briefing.evening", {}),
        "read the morning briefing": ("briefing.read", {"kind": "morning"}),
    }
    if lowered in view_map:
        capability, arguments = view_map[lowered]
        return ResolvedIntent(capability, dict(arguments))
    if "tomorrow's calendar" in lowered or "calendar tomorrow" in lowered:
        return ResolvedIntent("calendar.show", {"date": "tomorrow"})
    if "today's calendar" in lowered or "calendar today" in lowered:
        return ResolvedIntent("calendar.show", {"date": "today"})
    weather_location = _location(lowered)
    if "weather" in lowered and weather_location:
        return ResolvedIntent("weather.show", {"location": weather_location})
    if "rain" in lowered and "weekend" in lowered:
        return ResolvedIntent(
            "weather.forecast",
            {"location": weather_location or context.selected_location, "period": "weekend"},
        )
    add_match = re.match(r"add (.+) to the (.+) shopping list", lowered)
    if add_match:
        item, list_name = add_match.group(1), _list_name(add_match.group(2), context)
        return ResolvedIntent("shopping.add", {"item": item, "list": list_name})
    add_simple = re.match(r"add (.+)", lowered)
    if add_simple and context.current_view == "SHOPPING":
        return ResolvedIntent(
            "shopping.add", {"item": add_simple.group(1), "list": context.selected_list}
        )
    remove_match = re.match(r"remove (?:the )?(.+)", lowered)
    if remove_match and (
        context.current_view == "SHOPPING" or "shopping" in lowered or "list" in lowered
    ):
        item = remove_match.group(1).replace(" from the shopping list", "").strip()
        return ResolvedIntent("shopping.remove", {"item": item, "list": context.selected_list})
    if lowered in {"remove the coffee", "remove coffee"}:
        return ResolvedIntent("shopping.remove", {"item": "coffee", "list": context.selected_list})
    remind = re.match(r"remind me (.+) to (.+)", lowered)
    if remind:
        due = _parse_due(remind.group(1), timezone)
        return ResolvedIntent("reminders.create", {"title": remind.group(2), "due_at": due})
    if lowered.startswith("open "):
        return ResolvedIntent("launcher.open", {"name": lowered.removeprefix("open ").strip()})
    add_widget = re.match(r"add the (.+) widget(?: to the home screen)?", lowered)
    if add_widget:
        return ResolvedIntent("dashboard.widget.add", {"widget": add_widget.group(1)})
    hide_widget = re.match(r"hide the (.+) widget", lowered)
    if hide_widget:
        return ResolvedIntent("dashboard.widget.hide", {"widget": hide_widget.group(1)})
    if lowered.startswith("move ") and " to the top" in lowered:
        widget = lowered.removeprefix("move ").replace(" to the top", "").strip()
        return ResolvedIntent("dashboard.widget.move", {"widget": widget, "index": 0})
    if lowered.startswith("show ") and lowered.endswith(" full screen"):
        name = lowered.removeprefix("show ").removesuffix(" full screen").strip()
        return ResolvedIntent("launcher.open", {"name": name})
    area_match = re.match(r"show the (.+) room", lowered)
    if area_match:
        return ResolvedIntent("hass.area.show", {"area": area_match.group(1) + " room"})
    if lowered in {"show the living room", "show living room"}:
        return ResolvedIntent("hass.area.show", {"area": "living room"})
    lights_off = re.match(r"turn off the (.+) lights?", lowered)
    if lights_off:
        return ResolvedIntent("hass.light.off", {"area": lights_off.group(1), "name": "lights"})
    lights_on = re.match(r"turn on the (.+) lights?", lowered)
    if lights_on:
        return ResolvedIntent("hass.light.on", {"area": lights_on.group(1), "name": "lights"})
    if "temperature" in lowered and ("downstairs" in lowered or "kitchen" in lowered):
        area = "kitchen" if "kitchen" in lowered else "downstairs"
        return ResolvedIntent("hass.sensor.read", {"area": area, "name": "temperature"})
    if lowered.startswith("activate the ") and lowered.endswith(" scene"):
        name = lowered.removeprefix("activate the ").removesuffix(" scene").strip()
        return ResolvedIntent("hass.scene.activate", {"name": name})
    storage = re.match(r"how much storage does (.+) have left", lowered)
    if storage:
        return ResolvedIntent("infrastructure.storage", {"host": storage.group(1)})
    if lowered.startswith("show ") and "'s gpu" in lowered:
        host = lowered.removeprefix("show ").replace("'s gpu", "").strip()
        return ResolvedIntent("infrastructure.host", {"host": host})
    if lowered.startswith("show "):
        target = lowered.removeprefix("show ").strip()
        application_targets = {
            "wilson": ("infrastructure.host", {"host": "wilson"}),
            "bertha": ("infrastructure.host", {"host": "bertha"}),
            "auditus": ("ai.status", {"name": "auditus"}),
            "ollama": ("ai.status", {"name": "ollama"}),
            "hailo": ("ai.status", {"name": "hailo"}),
            "heimdall": ("applications.show", {"name": "heimdall"}),
            "the cosmic architect server": (
                "applications.show",
                {"name": "cosmic architect"},
            ),
            "cosmic architect": ("applications.show", {"name": "cosmic architect"}),
        }
        if target in application_targets:
            capability, arguments = application_targets[target]
            return ResolvedIntent(capability, dict(arguments))
        views = {
            "weather": "WEATHER",
            "calendar": "CALENDAR",
            "tasks": "TASKS",
            "chores": "CHORES",
            "shopping": "SHOPPING",
            "reminders": "REMINDERS",
            "inbox": "INBOX",
            "notifications": "NOTIFICATIONS",
            "media": "MEDIA",
            "gamehendge": "GAMEHENDGE",
            "knowledge": "KNOWLEDGE",
            "settings": "SETTINGS",
            "diagnostics": "DIAGNOSTICS",
        }
        if target in views:
            return ResolvedIntent("presentation.show", {"view": views[target]})
    infra = parse_infrastructure_intent(text)
    if infra is not None:
        return ResolvedIntent(
            "gamehendge.status", {"intent": infra.name, "host": infra.host}, infrastructure=True
        )
    return None


def parse_llm_proposal(raw: str) -> ResolvedIntent | None:
    text = raw.strip()
    if not (text.startswith("{") and text.endswith("}")):
        return None
    import json

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    capability = payload.get("capability")
    arguments = payload.get("arguments") or {}
    if not isinstance(capability, str) or not isinstance(arguments, dict):
        return None
    if any(token in capability for token in ("shell", "ssh", "http://", "https://")):
        return None
    return ResolvedIntent(capability, arguments)


def _location(text: str) -> str | None:
    for name in ("homestead", "farm", "home"):
        if name in text:
            return name
    return None


def _list_name(raw: str, context: ConversationContext) -> str:
    cleaned = raw.replace("shopping list", "").strip()
    return LIST_ALIASES.get(cleaned, cleaned.title() or context.selected_list)


def _parse_due(phrase: str, timezone: str) -> str:
    zone = ZoneInfo(timezone)
    now = datetime.now(zone)
    hour = 9
    minute = 0
    match = re.search(r"at (\d{1,2})(?::(\d{2}))?", phrase)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        if ("evening" in phrase or "pm" in phrase) and hour < 12:
            hour += 12
    day = now
    if "tomorrow" in phrase:
        day = now + timedelta(days=1)
    due = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return due.astimezone(UTC).isoformat()
