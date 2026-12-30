"""Local household integrations backed by SQLite."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mockingbird.capabilities.models import (
    CapabilityCategory,
    ConfirmationPolicy,
    DataFreshness,
    PrivacyClass,
    RiskLevel,
)
from mockingbird.household.apps import (
    ChoreApp,
    LocalCalendar,
    ReminderApp,
    ShoppingApp,
    acknowledge_notification,
    list_notifications,
)
from mockingbird.household.store import HouseholdStore
from mockingbird.integrations.framework import STRING, descriptor, fail, health, ok
from mockingbird.presentation.controller import PresentationController


class ShoppingIntegration:
    identifier = "shopping"
    display_name = "Shopping lists"
    provider_type = "local-sqlite"

    def __init__(self, app: ShoppingApp, presentation: PresentationController) -> None:
        self.app = app
        self.presentation = presentation

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    def capabilities(self) -> list:
        return [
            descriptor(
                "shopping.list",
                self.identifier,
                "List shopping items",
                CapabilityCategory.READ,
                properties={"list": STRING},
            ),
            descriptor(
                "shopping.add",
                self.identifier,
                "Add shopping item",
                CapabilityCategory.CREATE,
                risk=RiskLevel.ROUTINE,
                properties={
                    "item": STRING,
                    "list": STRING,
                    "quantity": {"type": "number"},
                    "unit": STRING,
                },
                required=["item"],
                permission="household.write",
                idempotent=False,
            ),
            descriptor(
                "shopping.update",
                self.identifier,
                "Update shopping item",
                CapabilityCategory.UPDATE,
                risk=RiskLevel.ROUTINE,
                properties={"item": STRING, "list": STRING, "quantity": {"type": "number"}},
                required=["item"],
                permission="household.write",
            ),
            descriptor(
                "shopping.complete",
                self.identifier,
                "Complete shopping item",
                CapabilityCategory.COMPLETE,
                risk=RiskLevel.ROUTINE,
                properties={"item": STRING, "list": STRING},
                required=["item"],
                permission="household.write",
            ),
            descriptor(
                "shopping.remove",
                self.identifier,
                "Remove shopping item",
                CapabilityCategory.DELETE,
                risk=RiskLevel.ROUTINE,
                properties={"item": STRING, "list": STRING},
                required=["item"],
                permission="household.write",
            ),
            descriptor(
                "shopping.show",
                self.identifier,
                "Show shopping list",
                CapabilityCategory.NAVIGATE,
                properties={"list": STRING},
                display_behavior="navigate",
            ),
        ]

    def widgets(self) -> list[str]:
        return ["shopping"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 0, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="local sqlite",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        list_name = str(
            arguments.get("list") or self.presentation.state.selected_list or "Household"
        )
        self.presentation.set_list(list_name)
        if capability in {"shopping.list", "shopping.show"}:
            summary = self.app.summary(list_name)
            names = ", ".join(item["name"] for item in summary["items"][:8]) or "nothing"
            return ok(
                f"The {list_name} list has {summary['count']} items: {names}.",
                summary,
                display_view="SHOPPING",
            )
        item = str(arguments.get("item") or "")
        if capability == "shopping.add":
            record = self.app.add(
                item,
                list_name=list_name,
                quantity=arguments.get("quantity"),
                unit=arguments.get("unit"),
            )
            verb = "Updated" if record.get("duplicate") else "Added"
            return ok(
                f"{verb} {record['name']} on the {list_name} list.", record, display_view="SHOPPING"
            )
        if capability == "shopping.update":
            record = self.app.update(item, list_name=list_name, quantity=arguments.get("quantity"))
            return ok(f"Updated {record['name']}.", record, display_view="SHOPPING")
        if capability == "shopping.complete":
            record = self.app.complete(item, list_name=list_name)
            return ok(f"Completed {record['name']}.", record, display_view="SHOPPING")
        if capability == "shopping.remove":
            record = self.app.remove(item, list_name=list_name)
            return ok(
                f"Removed {record['name']} from the {list_name} list.",
                record,
                display_view="SHOPPING",
            )
        return fail("Unsupported shopping capability.")


class ChoresIntegration:
    identifier = "chores"
    display_name = "Chores"
    provider_type = "local-sqlite"

    def __init__(self, app: ChoreApp) -> None:
        self.app = app

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object"}

    def capabilities(self) -> list:
        return [
            descriptor("chores.list", self.identifier, "List chores", CapabilityCategory.READ),
            descriptor(
                "chores.create",
                self.identifier,
                "Create chore",
                CapabilityCategory.CREATE,
                risk=RiskLevel.ROUTINE,
                properties={
                    "title": STRING,
                    "due_at": STRING,
                    "recurrence": STRING,
                    "assignee": STRING,
                },
                required=["title"],
                permission="household.write",
                idempotent=False,
            ),
            descriptor(
                "chores.complete",
                self.identifier,
                "Complete chore",
                CapabilityCategory.COMPLETE,
                risk=RiskLevel.ROUTINE,
                properties={"title": STRING},
                required=["title"],
                permission="household.write",
            ),
            descriptor(
                "chores.assign",
                self.identifier,
                "Assign chore",
                CapabilityCategory.UPDATE,
                risk=RiskLevel.ROUTINE,
                properties={"title": STRING, "assignee": STRING},
                required=["title", "assignee"],
                permission="household.write",
            ),
            descriptor(
                "chores.reschedule",
                self.identifier,
                "Reschedule chore",
                CapabilityCategory.UPDATE,
                risk=RiskLevel.ROUTINE,
                properties={"title": STRING, "due_at": STRING},
                required=["title", "due_at"],
                permission="household.write",
            ),
            descriptor(
                "chores.show",
                self.identifier,
                "Show chores",
                CapabilityCategory.NAVIGATE,
                display_behavior="navigate",
            ),
        ]

    def widgets(self) -> list[str]:
        return ["household"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 0, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="local sqlite",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if capability in {"chores.list", "chores.show"}:
            items = self.app.list_chores()
            outstanding = [item["title"] for item in items]
            spoken = (
                "No outstanding chores."
                if not outstanding
                else "Outstanding chores: " + ", ".join(outstanding) + "."
            )
            return ok(spoken, {"items": items}, display_view="CHORES")
        if capability == "chores.create":
            record = self.app.create(
                str(arguments["title"]),
                due_at=arguments.get("due_at"),
                recurrence=arguments.get("recurrence"),
                assignee=arguments.get("assignee"),
            )
            return ok(f"Created chore {record['title']}.", record, display_view="CHORES")
        if capability == "chores.complete":
            record = self.app.complete(str(arguments["title"]))
            return ok(f"Completed {record['title']}.", record, display_view="CHORES")
        if capability == "chores.assign":
            record = self.app.assign(str(arguments["title"]), str(arguments["assignee"]))
            return ok(
                f"Assigned {record['title']} to {record['assignee']}.",
                record,
                display_view="CHORES",
            )
        if capability == "chores.reschedule":
            record = self.app.reschedule(str(arguments["title"]), str(arguments["due_at"]))
            return ok(f"Rescheduled {record['title']}.", record, display_view="CHORES")
        return fail("Unsupported chores capability.")


class RemindersIntegration:
    identifier = "reminders"
    display_name = "Reminders"
    provider_type = "local-sqlite"

    def __init__(self, app: ReminderApp) -> None:
        self.app = app

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object"}

    def capabilities(self) -> list:
        return [
            descriptor(
                "reminders.list", self.identifier, "List reminders", CapabilityCategory.READ
            ),
            descriptor(
                "reminders.create",
                self.identifier,
                "Create reminder",
                CapabilityCategory.CREATE,
                risk=RiskLevel.ROUTINE,
                properties={"title": STRING, "due_at": STRING, "priority": STRING},
                required=["title", "due_at"],
                permission="household.write",
                idempotent=False,
            ),
            descriptor(
                "reminders.snooze",
                self.identifier,
                "Snooze reminder",
                CapabilityCategory.UPDATE,
                risk=RiskLevel.ROUTINE,
                properties={"title": STRING, "minutes": {"type": "number"}},
                required=["title"],
                permission="household.write",
            ),
            descriptor(
                "reminders.dismiss",
                self.identifier,
                "Dismiss reminder",
                CapabilityCategory.COMPLETE,
                risk=RiskLevel.ROUTINE,
                properties={"title": STRING},
                required=["title"],
                permission="household.write",
            ),
            descriptor(
                "reminders.show",
                self.identifier,
                "Show reminders",
                CapabilityCategory.NAVIGATE,
                display_behavior="navigate",
            ),
        ]

    def widgets(self) -> list[str]:
        return ["reminders"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 0, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="local sqlite",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if capability in {"reminders.list", "reminders.show"}:
            items = self.app.list_reminders()
            spoken = (
                "No upcoming reminders."
                if not items
                else "Reminders: " + ", ".join(item["title"] for item in items) + "."
            )
            return ok(spoken, {"items": items}, display_view="REMINDERS")
        if capability == "reminders.create":
            record = self.app.create(
                str(arguments["title"]),
                str(arguments["due_at"]),
                priority=str(arguments.get("priority") or "normal"),
            )
            return ok(f"Reminder set: {record['title']}.", record, display_view="REMINDERS")
        if capability == "reminders.snooze":
            minutes = int(arguments.get("minutes") or 10)
            record = self.app.snooze(str(arguments["title"]), minutes)
            return ok(f"Snoozed {record['title']}.", record, display_view="REMINDERS")
        if capability == "reminders.dismiss":
            record = self.app.dismiss(str(arguments["title"]))
            return ok(f"Dismissed {record['title']}.", record, display_view="REMINDERS")
        return fail("Unsupported reminders capability.")


class CalendarIntegration:
    identifier = "calendar"
    display_name = "Calendar"
    provider_type = "local-sqlite"

    def __init__(self, calendar: LocalCalendar, timezone: str) -> None:
        self.calendar = calendar
        self.timezone = timezone

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {"provider": {"type": "string"}}}

    def capabilities(self) -> list:
        return [
            descriptor(
                "calendar.agenda",
                self.identifier,
                "Show agenda",
                CapabilityCategory.READ,
                properties={"date": STRING},
            ),
            descriptor(
                "calendar.show",
                self.identifier,
                "Show calendar",
                CapabilityCategory.NAVIGATE,
                properties={"date": STRING},
                display_behavior="navigate",
            ),
            descriptor(
                "calendar.create",
                self.identifier,
                "Create event",
                CapabilityCategory.CREATE,
                risk=RiskLevel.ROUTINE,
                confirmation=ConfirmationPolicy.VOICE,
                properties={"title": STRING, "start_at": STRING, "end_at": STRING},
                required=["title", "start_at", "end_at"],
                permission="calendar.write",
                idempotent=False,
            ),
            descriptor(
                "calendar.cancel",
                self.identifier,
                "Cancel event",
                CapabilityCategory.DELETE,
                risk=RiskLevel.SENSITIVE,
                confirmation=ConfirmationPolicy.OPERATOR,
                properties={"event_id": STRING},
                required=["event_id"],
                permission="calendar.write",
                privacy=PrivacyClass.PERSONAL,
            ),
        ]

    def widgets(self) -> list[str]:
        return ["agenda"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 0, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="local demonstration calendar",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        day = _resolve_day(str(arguments.get("date") or "today"), self.timezone)
        if capability in {"calendar.agenda", "calendar.show"}:
            events = self.calendar.agenda(day)
            spoken = _agenda_speech(events, day)
            return ok(
                spoken, {"date": day.date().isoformat(), "events": events}, display_view="CALENDAR"
            )
        if capability == "calendar.create":
            record = self.calendar.add_event(
                str(arguments["title"]),
                str(arguments["start_at"]),
                str(arguments["end_at"]),
            )
            return ok(f"Created {record['title']}.", record, display_view="CALENDAR")
        if capability == "calendar.cancel":
            self.calendar.cancel(str(arguments["event_id"]))
            return ok(
                "Event cancelled.", {"event_id": arguments["event_id"]}, display_view="CALENDAR"
            )
        return fail("Unsupported calendar capability.")


class NotificationsIntegration:
    identifier = "notifications"
    display_name = "Notifications"
    provider_type = "local-sqlite"

    def __init__(self, store: HouseholdStore) -> None:
        self.store = store

    def configuration_schema(self) -> dict[str, Any]:
        return {"type": "object"}

    def capabilities(self) -> list:
        return [
            descriptor(
                "notifications.list", self.identifier, "List notifications", CapabilityCategory.READ
            ),
            descriptor(
                "notifications.show",
                self.identifier,
                "Show notifications",
                CapabilityCategory.NAVIGATE,
                display_behavior="navigate",
            ),
            descriptor(
                "notifications.ack",
                self.identifier,
                "Acknowledge notification",
                CapabilityCategory.COMPLETE,
                properties={"event_id": STRING},
                required=["event_id"],
                permission="household.write",
            ),
        ]

    def widgets(self) -> list[str]:
        return ["notifications"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 0, "local": True}

    async def health(self):
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="local sqlite",
            freshness=DataFreshness.LIVE,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if capability in {"notifications.list", "notifications.show"}:
            items = list_notifications(self.store, unread_only=True)
            spoken = (
                "No unread notifications."
                if not items
                else f"You have {len(items)} unread notifications."
            )
            public = [
                {
                    "event_id": item["event_id"],
                    "title": item["title"],
                    "priority": item["priority"],
                    "source": item["source"],
                }
                for item in items
            ]
            return ok(spoken, {"items": public, "unread": len(items)}, display_view="NOTIFICATIONS")
        if capability == "notifications.ack":
            acknowledge_notification(self.store, str(arguments["event_id"]))
            return ok("Notification acknowledged.", {"event_id": arguments["event_id"]})
        return fail("Unsupported notifications capability.")


def _resolve_day(value: str, timezone: str) -> datetime:
    zone = ZoneInfo(timezone)
    now = datetime.now(zone)
    lowered = value.lower()
    if lowered in {"today", ""}:
        return now
    if lowered == "tomorrow":
        return now + timedelta(days=1)
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=zone)
        return parsed
    except ValueError:
        return now


def _agenda_speech(events: list[dict[str, Any]], day: datetime) -> str:
    label = day.strftime("%A")
    if not events:
        return f"There is nothing on the calendar for {label}."
    titles = []
    for event in events[:5]:
        if event.get("privacy") == "personal":
            titles.append("a private event")
        else:
            titles.append(str(event["title"]))
    return f"{label}: " + ", ".join(titles) + "."
