"""Presentation, briefing, and household navigation capabilities."""

from __future__ import annotations

from typing import Any

from mockingbird.capabilities.models import CapabilityCategory, DataFreshness
from mockingbird.household.apps import (
    ChoreApp,
    LocalCalendar,
    ReminderApp,
    ShoppingApp,
    list_notifications,
)
from mockingbird.household.store import HouseholdStore
from mockingbird.integrations.framework import STRING, descriptor, fail, health, ok
from mockingbird.integrations.weather import WeatherIntegration
from mockingbird.presentation.controller import PresentationController


class PresentationIntegration:
    identifier = "presentation"
    display_name = "Presentation"
    provider_type = "local"

    def __init__(self, controller: PresentationController) -> None:
        self.controller = controller

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object"}

    def capabilities(self) -> list:
        return [
            descriptor(
                "presentation.show",
                self.identifier,
                "Show view",
                CapabilityCategory.NAVIGATE,
                properties={"view": STRING, "date": STRING},
                required=["view"],
                display_behavior="navigate",
            ),
            descriptor(
                "presentation.home",
                self.identifier,
                "Go home",
                CapabilityCategory.NAVIGATE,
                display_behavior="navigate",
            ),
            descriptor(
                "presentation.back",
                self.identifier,
                "Go back",
                CapabilityCategory.NAVIGATE,
                display_behavior="navigate",
            ),
            descriptor(
                "presentation.quiet",
                self.identifier,
                "Quiet mode",
                CapabilityCategory.CONTROL,
                properties={"enabled": {"type": "boolean"}},
            ),
            descriptor(
                "presentation.dim",
                self.identifier,
                "Dim screen",
                CapabilityCategory.CONTROL,
                properties={"brightness": {"type": "number"}},
            ),
            descriptor(
                "presentation.cancel", self.identifier, "Cancel", CapabilityCategory.CONTROL
            ),
            descriptor(
                "presentation.confirm", self.identifier, "Confirm", CapabilityCategory.CONTROL
            ),
        ]

    def widgets(self) -> list[str]:
        return ["header", "voice"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 0, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="local presentation",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if capability == "presentation.show":
            state = self.controller.show(
                str(arguments["view"]), selected_date=arguments.get("date")
            )
            return ok(f"Showing {state.view.lower()}.", state.as_dict(), display_view=state.view)
        if capability == "presentation.home":
            state = self.controller.home()
            return ok("Home screen.", state.as_dict(), display_view="HOME")
        if capability == "presentation.back":
            state = self.controller.back()
            return ok(f"Showing {state.view.lower()}.", state.as_dict(), display_view=state.view)
        if capability == "presentation.quiet":
            enabled = bool(arguments.get("enabled", True))
            state = self.controller.set_quiet(enabled)
            return ok("Quiet mode enabled." if enabled else "Quiet mode disabled.", state.as_dict())
        if capability == "presentation.dim":
            state = self.controller.dim(float(arguments.get("brightness") or 0.4))
            return ok("Screen dimmed.", state.as_dict())
        if capability == "presentation.cancel":
            return ok("Cancelled.", {"cancelled": True})
        if capability == "presentation.confirm":
            return fail("Spoken confirmation is not sufficient authorization.")
        return fail("Unsupported presentation capability.")


class BriefingIntegration:
    identifier = "briefing"
    display_name = "Briefings"
    provider_type = "local"

    def __init__(
        self,
        *,
        weather: WeatherIntegration,
        calendar: LocalCalendar,
        chores: ChoreApp,
        reminders: ReminderApp,
        shopping: ShoppingApp,
        store: HouseholdStore,
        presentation: PresentationController,
        timezone: str,
    ) -> None:
        self.weather = weather
        self.calendar = calendar
        self.chores = chores
        self.reminders = reminders
        self.shopping = shopping
        self.store = store
        self.presentation = presentation
        self.timezone = timezone

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object"}

    def capabilities(self) -> list:
        return [
            descriptor(
                "briefing.morning", self.identifier, "Morning briefing", CapabilityCategory.ANNOUNCE
            ),
            descriptor(
                "briefing.evening", self.identifier, "Evening briefing", CapabilityCategory.ANNOUNCE
            ),
            descriptor(
                "briefing.show",
                self.identifier,
                "Show briefing",
                CapabilityCategory.NAVIGATE,
                properties={"kind": STRING},
                display_behavior="navigate",
            ),
            descriptor(
                "briefing.read",
                self.identifier,
                "Read briefing",
                CapabilityCategory.ANNOUNCE,
                properties={"kind": STRING},
            ),
        ]

    def widgets(self) -> list[str]:
        return ["agenda", "weather", "household"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 60, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="structured briefings",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        kind = (
            "evening"
            if capability == "briefing.evening" or arguments.get("kind") == "evening"
            else "morning"
        )
        payload = await self.compose(kind)
        spoken = payload["spoken"]
        if self.presentation.state.quiet_mode and capability == "briefing.read":
            spoken = "Quiet mode is on. The briefing is on the display."
        return ok(spoken, payload, display_view="HOME")

    async def compose(self, kind: str) -> dict[str, Any]:
        weather = await self.weather.snapshot()
        chores = self.chores.list_chores()
        reminders = self.reminders.list_reminders()
        shopping = self.shopping.summary()
        notifications = list_notifications(self.store, unread_only=True)
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        zone = ZoneInfo(self.timezone)
        today = datetime.now(zone)
        agenda_day = today if kind == "morning" else today + timedelta(days=1)
        events = self.calendar.agenda(agenda_day)
        household_events = [
            {
                "title": event["title"] if event.get("privacy") != "personal" else "Private event",
                "start_at": event["start_at"],
            }
            for event in events
        ]
        missing: list[str] = []
        if weather.get("temperature") is None:
            missing.append("weather")
        parts = []
        if kind == "morning":
            if weather.get("temperature") is not None:
                label = (
                    "Simulated weather" if weather.get("freshness") == "simulated" else "Weather"
                )
                parts.append(
                    f"{label}: {weather.get('condition')} at {weather.get('temperature')} degrees."
                )
            else:
                parts.append("Weather is unavailable.")
            alerts = weather.get("alerts") or []
            if alerts:
                parts.append("Official weather alerts are active.")
            parts.append(
                "Agenda: "
                + (", ".join(item["title"] for item in household_events) or "nothing scheduled")
                + "."
            )
            parts.append(
                "Chores: "
                + (", ".join(item["title"] for item in chores) or "none outstanding")
                + "."
            )
            parts.append(
                "Reminders: " + (", ".join(item["title"] for item in reminders) or "none") + "."
            )
            parts.append(f"Unread notifications: {len(notifications)}.")
        else:
            parts.append(
                "Remaining chores: " + (", ".join(item["title"] for item in chores) or "none") + "."
            )
            parts.append(
                "Tomorrow: "
                + (", ".join(item["title"] for item in household_events) or "nothing scheduled")
                + "."
            )
            parts.append(
                "Upcoming reminders: "
                + (", ".join(item["title"] for item in reminders) or "none")
                + "."
            )
            parts.append(f"Shopping items outstanding: {shopping['count']}.")
        return {
            "kind": kind,
            "weather": weather,
            "agenda": household_events,
            "chores": chores,
            "reminders": reminders,
            "notifications": len(notifications),
            "missing": missing,
            "spoken": " ".join(parts),
            "invented": False,
        }
