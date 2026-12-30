"""In-process event bus with bounded subscribers."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

Handler = Callable[[dict[str, Any]], Awaitable[None] | None]


class EventBus:
    def __init__(self, *, max_queue: int = 64) -> None:
        self.max_queue = max_queue
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=max_queue)
        self.published = 0
        self.dropped = 0

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        event = {"type": event_type, **payload}
        try:
            self._queue.put_nowait(event)
            self.published += 1
        except asyncio.QueueFull:
            self.dropped += 1
            return
        for handler in [*self._handlers.get(event_type, []), *self._handlers.get("*", [])]:
            result = handler(event)
            if asyncio.iscoroutine(result):
                await result

    def depth(self) -> int:
        return self._queue.qsize()
