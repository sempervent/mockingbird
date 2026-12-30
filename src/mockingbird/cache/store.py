"""Per-provider cache with stale indicators and bounded retries."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from mockingbird.household.store import HouseholdStore

Fetcher = Callable[[], Awaitable[dict[str, Any]]]


class CacheService:
    def __init__(self, store: HouseholdStore) -> None:
        self.store = store
        self._locks: dict[str, asyncio.Lock] = {}
        self.request_count = 0

    def _lock_for(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    async def get_or_refresh(
        self,
        key: str,
        fetcher: Fetcher,
        *,
        provider: str,
        ttl_seconds: float,
        timeout_seconds: float = 8.0,
        retries: int = 2,
        backoff_seconds: float = 0.2,
        force: bool = False,
    ) -> dict[str, Any]:
        cached = await asyncio.to_thread(self.store.get_cache, key)
        if cached and not cached["stale"] and not force:
            return {
                "payload": cached["payload"],
                "freshness": "cached" if cached["freshness"] != "simulated" else "simulated",
                "fetched_at": cached["fetched_at"],
                "stale": False,
                "provider": cached["provider"],
            }
        async with self._lock_for(key):
            cached = await asyncio.to_thread(self.store.get_cache, key)
            if cached and not cached["stale"] and not force:
                return {
                    "payload": cached["payload"],
                    "freshness": "cached" if cached["freshness"] != "simulated" else "simulated",
                    "fetched_at": cached["fetched_at"],
                    "stale": False,
                    "provider": cached["provider"],
                }
            last_error = "unavailable"
            delay = backoff_seconds
            for attempt in range(max(1, retries)):
                try:
                    self.request_count += 1
                    payload = await asyncio.wait_for(fetcher(), timeout=timeout_seconds)
                    freshness = str(payload.get("freshness") or "live")
                    await asyncio.to_thread(
                        self.store.put_cache,
                        key,
                        payload,
                        freshness=freshness,
                        provider=provider,
                        ttl_seconds=ttl_seconds,
                    )
                    stored = await asyncio.to_thread(self.store.get_cache, key)
                    return {
                        "payload": payload,
                        "freshness": freshness,
                        "fetched_at": stored["fetched_at"] if stored else None,
                        "stale": False,
                        "provider": provider,
                    }
                except Exception as exc:
                    last_error = str(exc)
                    if attempt + 1 < retries:
                        await asyncio.sleep(delay)
                        delay *= 2
            if cached:
                return {
                    "payload": cached["payload"],
                    "freshness": "stale",
                    "fetched_at": cached["fetched_at"],
                    "stale": True,
                    "provider": cached["provider"],
                    "error": last_error,
                }
            return {
                "payload": {},
                "freshness": "unavailable",
                "fetched_at": None,
                "stale": False,
                "provider": provider,
                "error": last_error,
            }
