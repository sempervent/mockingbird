"""Queued spoken announcements with quiet hours and deduplication."""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from mockingbird.config import NotificationConfig
from mockingbird.events.schema import NotificationEvent

PRIORITY_ORDER = {"urgent": 0, "high": 1, "normal": 2, "low": 3}


class NotificationManager:
    def __init__(self, config: NotificationConfig) -> None:
        self.config = config
        self._queue: deque[NotificationEvent] = deque()
        self._seen: dict[str, datetime] = {}
        self.recent: list[NotificationEvent] = []
        self.accepted = 0
        self.suppressed = 0

    def submit(self, event: NotificationEvent, *, now: datetime | None = None) -> bool:
        current = now or datetime.now(UTC)
        if not self.config.enabled:
            self.suppressed += 1
            return False
        if event.expires_at is not None and event.expires_at <= current:
            self.suppressed += 1
            return False
        if self._is_duplicate(event, current):
            self.suppressed += 1
            return False
        if self.config.do_not_disturb and event.priority != "urgent":
            self.suppressed += 1
            return False
        if self._in_quiet_hours(current) and event.priority not in {"high", "urgent"}:
            self.suppressed += 1
            return False
        if len(self._queue) >= self.config.max_queue:
            self._queue.pop()
        self._queue.appendleft(event) if event.priority == "urgent" else self._queue.append(event)
        self._seen[event.key()] = current
        self.recent.append(event)
        self.recent = self.recent[-16:]
        self.accepted += 1
        return True

    def pop_ready(self, *, conversation_active: bool) -> NotificationEvent | None:
        if not self._queue:
            return None
        ordered = sorted(self._queue, key=lambda item: PRIORITY_ORDER[item.priority])
        candidate = ordered[0]
        if conversation_active and candidate.priority != "urgent":
            return None
        self._queue.remove(candidate)
        return candidate

    def depth(self) -> int:
        return len(self._queue)

    def _is_duplicate(self, event: NotificationEvent, now: datetime) -> bool:
        previous = self._seen.get(event.key())
        if previous is None:
            return False
        return (now - previous).total_seconds() < self.config.dedupe_seconds

    def _in_quiet_hours(self, now: datetime) -> bool:
        zone = ZoneInfo(self.config.timezone)
        local = now.astimezone(zone).time()
        start = time.fromisoformat(self.config.quiet_hours_start)
        end = time.fromisoformat(self.config.quiet_hours_end)
        if start <= end:
            return start <= local < end
        return local >= start or local < end
