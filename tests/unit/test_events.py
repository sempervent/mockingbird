from __future__ import annotations

import pytest
from pydantic import ValidationError

from mockingbird.events.bus import EventBus
from mockingbird.events.schema import NotificationEvent


@pytest.mark.asyncio
async def test_event_bus_publish() -> None:
    bus = EventBus(max_queue=2)
    seen: list[str] = []

    async def handler(event: dict[str, object]) -> None:
        seen.append(str(event["type"]))

    bus.subscribe("runtime", handler)
    await bus.publish("runtime", {"state": "IDLE"})
    assert seen == ["runtime"]
    assert bus.depth() == 1


def test_event_schema_rejects_blank() -> None:
    with pytest.raises(ValidationError):
        NotificationEvent(source=" ", type="x", title="t", message="m")
