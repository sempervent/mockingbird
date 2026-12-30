"""Cooperative cancellation tokens."""

from __future__ import annotations

import asyncio

from mockingbird.errors import CancellationError


class CancelToken:
    """A lightweight cancellation flag shared across a conversation turn."""

    def __init__(self) -> None:
        self._event = asyncio.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise CancellationError("operation cancelled")

    async def wait(self) -> None:
        await self._event.wait()

    def reset(self) -> None:
        self._event = asyncio.Event()
