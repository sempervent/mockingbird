"""Local shopping lists, chores, reminders, notifications, and calendar."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mockingbird.errors import MockingbirdError
from mockingbird.household.store import HouseholdStore, new_id, require_text, utc_now


def _normalize(name: str) -> str:
    return " ".join(name.lower().split())


class ShoppingApp:
    def __init__(self, store: HouseholdStore) -> None:
        self.store = store

    def ensure_list(self, name: str) -> dict[str, Any]:
        cleaned = require_text(name, "list name")
        row = self.store.query_one(
            "SELECT * FROM shopping_lists WHERE lower(name) = ?",
            (_normalize(cleaned),),
        )
        if row is not None:
            return dict(row)
        list_id = new_id()
        self.store.execute(
            "INSERT INTO shopping_lists(id, name, created_at) VALUES (?, ?, ?)",
            (list_id, cleaned, utc_now()),
        )
        return {"id": list_id, "name": cleaned, "created_at": utc_now()}

    def lists(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.query("SELECT * FROM shopping_lists ORDER BY name")]

    def items(
        self, list_name: str | None = None, *, include_completed: bool = False
    ) -> list[dict[str, Any]]:
        if list_name:
            shopping_list = self.ensure_list(list_name)
            sql = "SELECT * FROM shopping_items WHERE list_id = ?"
            params: tuple[Any, ...] = (shopping_list["id"],)
        else:
            sql = "SELECT * FROM shopping_items"
            params = ()
        if not include_completed:
            sql += " AND completed = 0" if "WHERE" in sql else " WHERE completed = 0"
        sql += " ORDER BY created_at"
        return [dict(row) for row in self.store.query(sql, params)]

    def add(
        self,
        name: str,
        *,
        list_name: str = "Household",
        quantity: float | None = None,
        unit: str | None = None,
        category: str | None = None,
        store: str | None = None,
    ) -> dict[str, Any]:
        item_name = require_text(name, "item name")
        shopping_list = self.ensure_list(list_name)
        existing = self.store.query_one(
            """
            SELECT * FROM shopping_items
            WHERE list_id = ? AND lower(name) = ? AND completed = 0
            """,
            (shopping_list["id"], _normalize(item_name)),
        )
        now = utc_now()
        if existing is not None:
            new_quantity = existing["quantity"]
            if quantity is not None:
                new_quantity = (existing["quantity"] or 0) + quantity
            elif existing["quantity"] is not None:
                new_quantity = existing["quantity"] + 1
            self.store.execute(
                """
                UPDATE shopping_items
                SET quantity = ?, unit = COALESCE(?, unit), category = COALESCE(?, category),
                    store = COALESCE(?, store), updated_at = ?
                WHERE id = ?
                """,
                (new_quantity, unit, category, store, now, existing["id"]),
            )
            updated = dict(existing)
            updated["quantity"] = new_quantity
            updated["duplicate"] = True
            return updated
        item_id = new_id()
        self.store.execute(
            """
            INSERT INTO shopping_items(
                id, list_id, name, quantity, unit, category, store,
                completed, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (item_id, shopping_list["id"], item_name, quantity, unit, category, store, now, now),
        )
        return {
            "id": item_id,
            "list_id": shopping_list["id"],
            "list_name": shopping_list["name"],
            "name": item_name,
            "quantity": quantity,
            "unit": unit,
            "category": category,
            "store": store,
            "completed": 0,
            "duplicate": False,
        }

    def update(self, name: str, *, list_name: str = "Household", **fields: Any) -> dict[str, Any]:
        item = self._find_open(name, list_name)
        quantity = fields.get("quantity", item["quantity"])
        unit = fields.get("unit", item["unit"])
        category = fields.get("category", item["category"])
        store_name = fields.get("store", item["store"])
        self.store.execute(
            """
            UPDATE shopping_items
            SET quantity = ?, unit = ?, category = ?, store = ?, updated_at = ?
            WHERE id = ?
            """,
            (quantity, unit, category, store_name, utc_now(), item["id"]),
        )
        item.update({"quantity": quantity, "unit": unit, "category": category, "store": store_name})
        return item

    def complete(self, name: str, *, list_name: str = "Household") -> dict[str, Any]:
        item = self._find_open(name, list_name)
        self.store.execute(
            "UPDATE shopping_items SET completed = 1, updated_at = ? WHERE id = ?",
            (utc_now(), item["id"]),
        )
        item["completed"] = 1
        return item

    def remove(self, name: str, *, list_name: str = "Household") -> dict[str, Any]:
        item = self._find_open(name, list_name)
        self.store.execute("DELETE FROM shopping_items WHERE id = ?", (item["id"],))
        return item

    def summary(self, list_name: str = "Household") -> dict[str, Any]:
        items = self.items(list_name)
        recent = list(reversed(items[-5:]))
        return {
            "list": list_name,
            "count": len(items),
            "items": items,
            "recent": recent,
        }

    def _find_open(self, name: str, list_name: str) -> dict[str, Any]:
        shopping_list = self.ensure_list(list_name)
        row = self.store.query_one(
            """
            SELECT * FROM shopping_items
            WHERE list_id = ? AND lower(name) = ? AND completed = 0
            """,
            (shopping_list["id"], _normalize(require_text(name, "item name"))),
        )
        if row is None:
            raise MockingbirdError(f"{name} is not on the {list_name} list")
        return dict(row)


class ChoreApp:
    def __init__(self, store: HouseholdStore) -> None:
        self.store = store

    def create(
        self,
        title: str,
        *,
        due_at: str | None = None,
        recurrence: str | None = None,
        assignee: str | None = None,
    ) -> dict[str, Any]:
        chore_id = new_id()
        kind = "recurring" if recurrence else "one_time"
        if recurrence and recurrence not in {"daily", "weekly", "monthly"}:
            raise MockingbirdError("recurrence must be daily, weekly, or monthly")
        record = {
            "id": chore_id,
            "title": require_text(title, "chore title"),
            "kind": kind,
            "due_at": due_at,
            "recurrence": recurrence,
            "assignee": assignee,
            "completed": 0,
            "created_at": utc_now(),
        }
        self.store.execute(
            """
            INSERT INTO chores(id, title, kind, due_at, recurrence, assignee, completed, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                record["id"],
                record["title"],
                record["kind"],
                record["due_at"],
                record["recurrence"],
                record["assignee"],
                record["created_at"],
            ),
        )
        return record

    def list_chores(self, *, include_completed: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM chores"
        if not include_completed:
            sql += " WHERE completed = 0"
        sql += " ORDER BY due_at IS NULL, due_at, title"
        items = [dict(row) for row in self.store.query(sql)]
        now = datetime.now(UTC)
        for item in items:
            item["overdue"] = bool(
                item["due_at"]
                and datetime.fromisoformat(item["due_at"]) < now
                and not item["completed"]
            )
        return items

    def complete(self, title: str) -> dict[str, Any]:
        chore = self._find(title)
        now = utc_now()
        self.store.execute(
            "INSERT INTO chore_history(id, chore_id, completed_at, assignee) VALUES (?, ?, ?, ?)",
            (new_id(), chore["id"], now, chore["assignee"]),
        )
        if chore["kind"] == "recurring" and chore["recurrence"]:
            next_due = _next_due(chore["due_at"], chore["recurrence"])
            self.store.execute(
                "UPDATE chores SET due_at = ?, completed = 0 WHERE id = ?",
                (next_due, chore["id"]),
            )
            chore["due_at"] = next_due
            chore["completed"] = 0
            chore["rescheduled"] = True
            return chore
        self.store.execute("UPDATE chores SET completed = 1 WHERE id = ?", (chore["id"],))
        chore["completed"] = 1
        return chore

    def assign(self, title: str, assignee: str) -> dict[str, Any]:
        chore = self._find(title)
        self.store.execute(
            "UPDATE chores SET assignee = ? WHERE id = ?",
            (require_text(assignee, "assignee"), chore["id"]),
        )
        chore["assignee"] = assignee
        return chore

    def reschedule(self, title: str, due_at: str) -> dict[str, Any]:
        chore = self._find(title)
        self.store.execute("UPDATE chores SET due_at = ? WHERE id = ?", (due_at, chore["id"]))
        chore["due_at"] = due_at
        return chore

    def history(self, title: str | None = None) -> list[dict[str, Any]]:
        if title:
            chore = self._find(title)
            rows = self.store.query(
                "SELECT * FROM chore_history WHERE chore_id = ? ORDER BY completed_at DESC",
                (chore["id"],),
            )
        else:
            rows = self.store.query("SELECT * FROM chore_history ORDER BY completed_at DESC")
        return [dict(row) for row in rows]

    def _find(self, title: str) -> dict[str, Any]:
        row = self.store.query_one(
            "SELECT * FROM chores WHERE lower(title) = ? AND completed = 0",
            (_normalize(require_text(title, "chore title")),),
        )
        if row is None:
            raise MockingbirdError(f"chore not found: {title}")
        return dict(row)


class ReminderApp:
    def __init__(self, store: HouseholdStore, timezone: str = "America/New_York") -> None:
        self.store = store
        self.timezone = timezone

    def create(
        self,
        title: str,
        due_at: str,
        *,
        recurrence: str | None = None,
        priority: str = "normal",
        notify: bool = True,
    ) -> dict[str, Any]:
        if priority not in {"low", "normal", "high", "urgent"}:
            raise MockingbirdError("invalid reminder priority")
        reminder_id = new_id()
        record = {
            "id": reminder_id,
            "title": require_text(title, "reminder title"),
            "due_at": due_at,
            "timezone": self.timezone,
            "recurrence": recurrence,
            "priority": priority,
            "snoozed_until": None,
            "acknowledged": 0,
            "notify": int(notify),
            "created_at": utc_now(),
        }
        self.store.execute(
            """
            INSERT INTO reminders(
                id, title, due_at, timezone, recurrence, priority, snoozed_until,
                acknowledged, notify, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL, 0, ?, ?)
            """,
            (
                record["id"],
                record["title"],
                record["due_at"],
                record["timezone"],
                record["recurrence"],
                record["priority"],
                record["notify"],
                record["created_at"],
            ),
        )
        return record

    def list_reminders(self, *, include_acknowledged: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM reminders"
        if not include_acknowledged:
            sql += " WHERE acknowledged = 0"
        sql += " ORDER BY due_at"
        return [dict(row) for row in self.store.query(sql)]

    def due(self, now: datetime | None = None) -> list[dict[str, Any]]:
        current = now or datetime.now(UTC)
        due_items: list[dict[str, Any]] = []
        for item in self.list_reminders():
            stamp = item["snoozed_until"] or item["due_at"]
            if datetime.fromisoformat(stamp) <= current:
                due_items.append(item)
        return due_items

    def snooze(self, title: str, minutes: int = 10) -> dict[str, Any]:
        reminder = self._find(title)
        until = (datetime.now(UTC) + timedelta(minutes=max(1, minutes))).isoformat()
        self.store.execute(
            "UPDATE reminders SET snoozed_until = ? WHERE id = ?",
            (until, reminder["id"]),
        )
        reminder["snoozed_until"] = until
        return reminder

    def dismiss(self, title: str) -> dict[str, Any]:
        reminder = self._find(title)
        if reminder["recurrence"] in {"daily", "weekly", "monthly"}:
            next_due = _next_due(reminder["due_at"], reminder["recurrence"])
            self.store.execute(
                "UPDATE reminders SET due_at = ?, snoozed_until = NULL, "
                "acknowledged = 0 WHERE id = ?",
                (next_due, reminder["id"]),
            )
            reminder["due_at"] = next_due
            reminder["acknowledged"] = 0
            return reminder
        self.store.execute(
            "UPDATE reminders SET acknowledged = 1 WHERE id = ?",
            (reminder["id"],),
        )
        reminder["acknowledged"] = 1
        return reminder

    def _find(self, title: str) -> dict[str, Any]:
        row = self.store.query_one(
            "SELECT * FROM reminders WHERE lower(title) = ? AND acknowledged = 0",
            (_normalize(require_text(title, "reminder title")),),
        )
        if row is None:
            raise MockingbirdError(f"reminder not found: {title}")
        return dict(row)


class LocalCalendar:
    def __init__(self, store: HouseholdStore, timezone: str = "America/New_York") -> None:
        self.store = store
        self.timezone = timezone
        if self.store.query_one("SELECT id FROM calendars WHERE id = ?", ("household",)) is None:
            self.store.execute(
                "INSERT INTO calendars(id, name, privacy) VALUES (?, ?, ?)",
                ("household", "Household", "household"),
            )

    def calendars(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.store.query("SELECT * FROM calendars ORDER BY name")]

    def add_event(
        self,
        title: str,
        start_at: str,
        end_at: str,
        *,
        calendar_id: str = "household",
        all_day: bool = False,
        recurrence: str | None = None,
        location: str | None = None,
        description: str | None = None,
        privacy: str = "household",
    ) -> dict[str, Any]:
        event_id = new_id()
        record = {
            "id": event_id,
            "calendar_id": calendar_id,
            "title": require_text(title, "event title"),
            "start_at": start_at,
            "end_at": end_at,
            "all_day": int(all_day),
            "timezone": self.timezone,
            "recurrence": recurrence,
            "location": location,
            "description": description,
            "privacy": privacy,
        }
        self.store.execute(
            """
            INSERT INTO calendar_events(
                id, calendar_id, title, start_at, end_at, all_day, timezone,
                recurrence, location, description, privacy
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"],
                record["calendar_id"],
                record["title"],
                record["start_at"],
                record["end_at"],
                record["all_day"],
                record["timezone"],
                record["recurrence"],
                record["location"],
                record["description"],
                record["privacy"],
            ),
        )
        return record

    def agenda(self, day: datetime, *, calendar_id: str | None = None) -> list[dict[str, Any]]:
        zone = ZoneInfo(self.timezone)
        local_day = day.astimezone(zone).date()
        start = datetime.combine(local_day, datetime.min.time(), tzinfo=zone).astimezone(UTC)
        end = start + timedelta(days=1)
        sql = "SELECT * FROM calendar_events WHERE start_at < ? AND end_at > ?"
        params: list[Any] = [end.isoformat(), start.isoformat()]
        if calendar_id:
            sql += " AND calendar_id = ?"
            params.append(calendar_id)
        sql += " ORDER BY start_at"
        events = [dict(row) for row in self.store.query(sql, tuple(params))]
        extras = self._expand_recurring(start, end, calendar_id)
        combined = {event["id"]: event for event in events}
        for event in extras:
            combined[event["id"] + ":" + event["start_at"]] = event
        return sorted(combined.values(), key=lambda item: item["start_at"])

    def upcoming(self, *, limit: int = 8) -> list[dict[str, Any]]:
        now = datetime.now(UTC).isoformat()
        rows = self.store.query(
            "SELECT * FROM calendar_events WHERE end_at >= ? ORDER BY start_at LIMIT ?",
            (now, limit),
        )
        return [dict(row) for row in rows]

    def cancel(self, event_id: str) -> None:
        self.store.execute("DELETE FROM calendar_events WHERE id = ?", (event_id,))

    def free_busy(self, start_at: str, end_at: str) -> list[dict[str, Any]]:
        rows = self.store.query(
            "SELECT * FROM calendar_events WHERE start_at < ? AND end_at > ? ORDER BY start_at",
            (end_at, start_at),
        )
        return [
            {
                "start_at": row["start_at"],
                "end_at": row["end_at"],
                "busy": True,
                "title": row["title"],
            }
            for row in rows
        ]

    def _expand_recurring(
        self,
        start: datetime,
        end: datetime,
        calendar_id: str | None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM calendar_events WHERE recurrence IS NOT NULL"
        params: tuple[Any, ...] = ()
        if calendar_id:
            sql += " AND calendar_id = ?"
            params = (calendar_id,)
        expanded: list[dict[str, Any]] = []
        for row in self.store.query(sql, params):
            event = dict(row)
            original_start = datetime.fromisoformat(event["start_at"])
            original_end = datetime.fromisoformat(event["end_at"])
            duration = original_end - original_start
            cursor = original_start
            recurrence = event["recurrence"]
            guard = 0
            while cursor < end and guard < 400:
                occurrence_end = cursor + duration
                if occurrence_end > start and cursor < end and cursor != original_start:
                    clone = dict(event)
                    clone["start_at"] = cursor.isoformat()
                    clone["end_at"] = occurrence_end.isoformat()
                    expanded.append(clone)
                cursor = _advance(cursor, recurrence)
                guard += 1
        return expanded


def persist_notification(store: HouseholdStore, event: dict[str, Any]) -> None:
    store.execute(
        """
        INSERT OR REPLACE INTO notifications(
            event_id, source, type, title, message, priority, category,
            created_at, expires_at, acknowledged, dedupe_key
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event["event_id"],
            event["source"],
            event["type"],
            event["title"],
            event["message"],
            event["priority"],
            event.get("category"),
            event["created_at"],
            event.get("expires_at"),
            int(event.get("acknowledged", 0)),
            event.get("dedupe_key"),
        ),
    )


def list_notifications(store: HouseholdStore, *, unread_only: bool = False) -> list[dict[str, Any]]:
    sql = "SELECT * FROM notifications"
    if unread_only:
        sql += " WHERE acknowledged = 0"
    sql += " ORDER BY created_at DESC"
    return [dict(row) for row in store.query(sql)]


def acknowledge_notification(store: HouseholdStore, event_id: str) -> None:
    store.execute("UPDATE notifications SET acknowledged = 1 WHERE event_id = ?", (event_id,))


def _next_due(due_at: str | None, recurrence: str) -> str:
    base = datetime.fromisoformat(due_at) if due_at else datetime.now(UTC)
    return _advance(base, recurrence).isoformat()


def _advance(moment: datetime, recurrence: str | None) -> datetime:
    if recurrence == "daily":
        return moment + timedelta(days=1)
    if recurrence == "weekly":
        return moment + timedelta(weeks=1)
    if recurrence == "monthly":
        month = moment.month + 1
        year = moment.year + (1 if month > 12 else 0)
        month = 1 if month > 12 else month
        day = min(moment.day, 28)
        return moment.replace(year=year, month=month, day=day)
    return moment + timedelta(days=1)
