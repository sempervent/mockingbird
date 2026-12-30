"""Household runtime wiring for integrations, presentation, and actions."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from mockingbird.apps.registry import load_application_registry
from mockingbird.cache.store import CacheService
from mockingbird.capabilities.executor import ActionExecutor
from mockingbird.capabilities.models import ActionRequest
from mockingbird.capabilities.policy import ActionPolicy
from mockingbird.capabilities.registry import CapabilityRegistry
from mockingbird.config import Settings
from mockingbird.events.aggregator import NotificationAggregator
from mockingbird.household.apps import (
    ChoreApp,
    LocalCalendar,
    ReminderApp,
    ShoppingApp,
    persist_notification,
)
from mockingbird.household.store import HouseholdStore
from mockingbird.integrations.butter import ButterClient, MockButterClient
from mockingbird.integrations.external import (
    CalDavIntegration,
    EmailIntegration,
    GamehendgeIntegration,
    HomeAssistantIntegration,
    SpotifyIntegration,
    YoutubeIntegration,
)
from mockingbird.integrations.local import (
    CalendarIntegration,
    ChoresIntegration,
    NotificationsIntegration,
    RemindersIntegration,
    ShoppingIntegration,
)
from mockingbird.integrations.nexus import ApplicationsIntegration
from mockingbird.integrations.presentation import BriefingIntegration, PresentationIntegration
from mockingbird.integrations.todoist import TodoistIntegration
from mockingbird.integrations.weather import WeatherIntegration
from mockingbird.interaction.context import ConversationContext
from mockingbird.interaction.pipeline import InteractionPipeline
from mockingbird.presentation.controller import PresentationController
from mockingbird.presentation.widgets import WidgetRegistry
from mockingbird.providers.llm.sanitize import sanitize_spoken_text


class HouseholdRuntime:
    def __init__(
        self,
        settings: Settings,
        prometheus: Any,
        llm: Any | None = None,
    ) -> None:
        self.settings = settings
        state_dir = Path(settings.runtime.state_dir)
        self.store = HouseholdStore(state_dir / "household.sqlite")
        self.aggregator = NotificationAggregator()
        self.cache = CacheService(self.store)
        self.presentation = PresentationController(
            return_home_seconds=settings.presentation.return_home_seconds,
            store=self.store,
        )
        if not self.store.get_preference("dashboard"):
            self.presentation.set_profile(settings.presentation.profile)
        self.widgets = WidgetRegistry()
        self.applications = load_application_registry(settings.applications.registry_file)
        self.context = ConversationContext(ttl_seconds=settings.presentation.context_ttl_seconds)
        timezone = settings.notifications.timezone
        self.shopping = ShoppingApp(self.store)
        self.chores = ChoreApp(self.store)
        self.reminders = ReminderApp(self.store, timezone=timezone)
        self.calendar = LocalCalendar(self.store, timezone=settings.calendar.timezone)
        self.weather = WeatherIntegration(
            settings.weather,
            self.cache,
            demo_mode=settings.runtime.demo_mode,
        )
        self.registry = CapabilityRegistry()
        demo_mode = settings.runtime.demo_mode
        self.spotify = SpotifyIntegration(settings.spotify, demo_mode=demo_mode)
        self.email = EmailIntegration(settings.email, demo_mode=demo_mode)
        self.todoist = TodoistIntegration(settings.todoist, demo_mode=demo_mode)
        self.hass = HomeAssistantIntegration(settings.homeassistant, demo_mode=demo_mode)
        self.butter = MockButterClient() if demo_mode else ButterClient(settings.butter)
        self.nexus = ApplicationsIntegration(
            self.applications,
            self.presentation,
            self.widgets,
            prometheus,
            settings,
            self.hass,
            self.butter,
        )
        integrations = [
            PresentationIntegration(self.presentation),
            ShoppingIntegration(self.shopping, self.presentation),
            ChoresIntegration(self.chores),
            RemindersIntegration(self.reminders),
            CalendarIntegration(self.calendar, settings.calendar.timezone),
            NotificationsIntegration(self.store),
            self.weather,
            self.todoist,
            CalDavIntegration(settings.calendar),
            self.email,
            self.spotify,
            YoutubeIntegration(settings.youtube, demo_mode=demo_mode),
            self.hass,
            GamehendgeIntegration(prometheus),
            self.nexus,
            BriefingIntegration(
                weather=self.weather,
                calendar=self.calendar,
                chores=self.chores,
                reminders=self.reminders,
                shopping=self.shopping,
                store=self.store,
                presentation=self.presentation,
                timezone=timezone,
            ),
        ]
        for integration in integrations:
            self.registry.register(integration)
        self.executor = ActionExecutor(self.registry, self.store, ActionPolicy())
        self.pipeline = InteractionPipeline(self)
        self.llm = llm
        self._refresh_task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        if settings.runtime.demo_mode:
            self.seed_demo()

    def seed_demo(self) -> None:
        if self.shopping.lists():
            return
        self.shopping.ensure_list("Household")
        self.shopping.ensure_list("Costco")
        self.shopping.add("rice", list_name="Household")
        self.shopping.add("coffee", list_name="Costco")
        self.chores.create("feed animals", recurrence="daily", due_at=datetime.now(UTC).isoformat())
        self.chores.create("check generator")
        due = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
        self.reminders.create("check the generator", due)
        zone = ZoneInfo(self.settings.calendar.timezone)
        start = datetime.now(zone).replace(hour=16, minute=0, second=0, microsecond=0)
        self.calendar.add_event(
            "Household planning",
            start.astimezone(UTC).isoformat(),
            (start + timedelta(hours=1)).astimezone(UTC).isoformat(),
        )
        persist_notification(
            self.store,
            {
                "event_id": "demo-note",
                "source": "mockingbird",
                "type": "household.demo",
                "title": "Demonstration notification",
                "message": "Simulated household notice.",
                "priority": "normal",
                "category": "demo",
                "created_at": datetime.now(UTC).isoformat(),
                "acknowledged": 0,
            },
        )

    async def start(self) -> None:
        await self.hass.start()
        if self._refresh_task is None or self._refresh_task.done():
            self._stop.clear()
            self._refresh_task = asyncio.create_task(self._refresh_loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._refresh_task is not None:
            self._refresh_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._refresh_task
            self._refresh_task = None
        await self.weather.aclose()
        await self.hass.aclose()
        self.store.close()

    async def handle_text(
        self,
        text: str,
        *,
        operator_authenticated: bool = False,
        source: str = "voice",
    ) -> dict[str, Any]:
        return await self.pipeline.handle(
            text,
            operator_authenticated=operator_authenticated,
            source=source,
        )

    async def execute_capability(
        self,
        capability: str,
        arguments: dict[str, Any] | None = None,
        *,
        operator_authenticated: bool = False,
        confirmed: bool = False,
        source: str = "api",
    ) -> dict[str, Any]:
        result, receipt = await self.executor.execute(
            ActionRequest(
                capability=capability,
                arguments=arguments or {},
                source=source,
                confirmed=confirmed,
                operator_authenticated=operator_authenticated,
            )
        )
        if result.display_view:
            self.presentation.show(result.display_view, selected_date=result.data.get("date"))
        payload_args = arguments or {}
        if capability.startswith("shopping.") and payload_args.get("list"):
            self.presentation.set_list(str(payload_args["list"]))
            self.context.selected_list = str(payload_args["list"])
        self.context.current_view = self.presentation.state.view
        self.context.touch()
        return {
            "result": result.as_dict(),
            "receipt": receipt.as_dict(),
            "presentation": self.presentation.state.as_dict(),
        }

    async def dashboard(self, *, operator_authenticated: bool = False) -> dict[str, Any]:
        self.presentation.tick()
        privacy = self.presentation.privacy_mode(operator_authenticated=operator_authenticated)
        weather = await self.weather.snapshot(self.presentation.state.selected_location)
        shopping = self.shopping.summary(self.presentation.state.selected_list)
        chores = self.chores.list_chores()
        reminders = self.reminders.list_reminders()
        from mockingbird.household.apps import list_notifications
        from mockingbird.integrations.local import _resolve_day

        day = _resolve_day(
            self.presentation.state.selected_date or "today", self.settings.calendar.timezone
        )
        events = self.calendar.agenda(day)
        if privacy == "household":
            events = [
                {
                    **event,
                    "title": event["title"] if event.get("privacy") != "personal" else "Busy",
                    "description": None,
                }
                for event in events
            ]
        notifications = list_notifications(self.store, unread_only=True)
        media_result = await self.spotify.execute("media.status", {})
        media = dict(media_result.get("data") or {})
        media_freshness = str(
            media_result.get("freshness") or ("live" if media_result.get("ok") else "unavailable")
        )
        email_result = await self.email.execute("email.unread", {})
        tasks_result = await self.todoist.execute("todoist.tasks", {})
        gamehendge = await self.registry.integration("gamehendge").execute("gamehendge.status", {})
        nexus_payloads = await self.nexus.widget_payloads()
        widget_payloads = {
            "header": {
                "freshness": "live",
                "data": {
                    "view": self.presentation.state.view,
                    "quiet_mode": self.presentation.state.quiet_mode,
                    "profile": self.presentation.state.profile,
                },
            },
            "weather": {"freshness": weather.get("freshness", "unavailable"), "data": weather},
            "agenda": {
                "freshness": "live" if events else "empty",
                "data": {"events": events, "date": day.date().isoformat()},
            },
            "household": {
                "freshness": "live" if chores or reminders else "empty",
                "data": {
                    "chores": chores,
                    "overdue": [item for item in chores if item.get("overdue")],
                    "reminders": reminders,
                },
            },
            "shopping": {"freshness": "live" if shopping["count"] else "empty", "data": shopping},
            "notifications": {
                "freshness": "live" if notifications else "empty",
                "data": {
                    "unread": len(notifications),
                    "items": [
                        {
                            "title": item["title"],
                            "priority": item["priority"],
                            "source": item["source"],
                        }
                        for item in notifications[:5]
                    ],
                },
            },
            "media": {"freshness": media_freshness, "data": media},
            "gamehendge": {
                "freshness": gamehendge.get("freshness", "unavailable"),
                "data": gamehendge.get("data") or {},
            },
            "voice": {"freshness": "live", "data": {}},
            "inbox": {
                "freshness": str(email_result.get("freshness") or "unavailable"),
                "data": {
                    "unread": (email_result.get("data") or {}).get("unread"),
                    "summary": "Private email is hidden on the shared display.",
                }
                if email_result.get("ok")
                else {"detail": email_result.get("spoken") or "Email unavailable."},
            },
            "reminders": {
                "freshness": "live" if reminders else "empty",
                "data": {"items": reminders},
            },
            "tasks": {
                "freshness": str(tasks_result.get("freshness") or "unavailable"),
                "data": dict(tasks_result.get("data") or {})
                if tasks_result.get("ok")
                else {"detail": tasks_result.get("spoken") or "Tasks unavailable."},
            },
        }
        for key, value in nexus_payloads.items():
            widget_payloads.setdefault(key, value)
        rendered = []
        identifiers = list(self.presentation.visible_widgets())
        for extra in ("tasks", "inbox", "reminders"):
            if extra not in identifiers:
                identifiers.append(extra)
        for identifier in identifiers:
            if identifier not in {item["identifier"] for item in self.widgets.list_widgets()}:
                continue
            payload = widget_payloads.get(identifier, {"freshness": "empty", "data": {}})
            data = payload.get("data")
            rendered.append(
                self.widgets.render(
                    identifier,
                    data if isinstance(data, dict) else {},
                    freshness=str(payload.get("freshness") or "unavailable"),
                    privacy_mode=privacy,
                    size=self.presentation.state.widget_sizes.get(identifier, "standard"),
                )
            )
        return {
            "presentation": self.presentation.state.as_dict(),
            "privacy": privacy,
            "widgets": rendered,
            "context": self.context.as_dict(),
            "demo_mode": self.settings.runtime.demo_mode,
        }

    def record_notification(self, event: Any) -> None:
        if not self.aggregator.accept(event):
            return
        persist_notification(
            self.store,
            {
                "event_id": event.event_id,
                "source": event.source,
                "type": event.type,
                "title": event.title,
                "message": event.message,
                "priority": event.priority,
                "created_at": event.created_at.isoformat(),
                "expires_at": event.expires_at.isoformat() if event.expires_at else None,
                "dedupe_key": event.dedupe_key,
            },
        )

    async def _refresh_loop(self) -> None:
        while not self._stop.is_set():
            try:
                await self.weather.snapshot(self.presentation.state.selected_location)
                self.presentation.tick()
                self.context.expire_if_needed()
                await asyncio.to_thread(self.store.apply_retention)
            except Exception as exc:
                _ = str(exc)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=30.0)
            except TimeoutError:
                continue

    def sanitize_untrusted(self, text: str) -> str:
        return sanitize_spoken_text(text)
