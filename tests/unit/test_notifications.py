from __future__ import annotations

from datetime import UTC, datetime, timedelta

from mockingbird.config import NotificationConfig
from mockingbird.events.notifications import NotificationManager
from mockingbird.events.schema import NotificationEvent


def _event(**kwargs: object) -> NotificationEvent:
    payload = {
        "source": "wilson",
        "type": "build.completed",
        "title": "Build finished",
        "message": "The ARM64 compilation has completed.",
        "priority": "normal",
    }
    payload.update(kwargs)
    return NotificationEvent.model_validate(payload)


def test_deduplication() -> None:
    manager = NotificationManager(
        NotificationConfig(quiet_hours_start="00:00", quiet_hours_end="00:00")
    )
    now = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
    assert manager.submit(_event(), now=now)
    assert manager.submit(_event(), now=now + timedelta(seconds=5)) is False


def test_quiet_hours_suppress_normal() -> None:
    manager = NotificationManager(
        NotificationConfig(quiet_hours_start="22:00", quiet_hours_end="07:00", timezone="UTC")
    )
    night = datetime(2026, 12, 29, 23, 0, tzinfo=UTC)
    assert manager.submit(_event(), now=night) is False
    assert manager.submit(_event(priority="urgent", title="Disk failing"), now=night) is True


def test_do_not_disturb() -> None:
    manager = NotificationManager(
        NotificationConfig(do_not_disturb=True, quiet_hours_start="00:00", quiet_hours_end="00:00")
    )
    now = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
    assert manager.submit(_event(), now=now) is False
    assert manager.submit(_event(priority="urgent", title="Evacuate"), now=now) is True


def test_conversation_blocks_non_urgent() -> None:
    manager = NotificationManager(
        NotificationConfig(quiet_hours_start="00:00", quiet_hours_end="00:00")
    )
    now = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
    manager.submit(_event(), now=now)
    assert manager.pop_ready(conversation_active=True) is None
    manager.submit(_event(priority="urgent", title="Now"), now=now)
    ready = manager.pop_ready(conversation_active=True)
    assert ready is not None
    assert ready.priority == "urgent"


def test_expiration() -> None:
    manager = NotificationManager(
        NotificationConfig(quiet_hours_start="00:00", quiet_hours_end="00:00")
    )
    now = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
    event = _event(expires_at=now - timedelta(seconds=1))
    assert manager.submit(event, now=now) is False
