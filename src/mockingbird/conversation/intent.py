"""Deterministic spoken intents for read-only infrastructure questions."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Intent:
    name: str
    host: str | None = None


HOST_ALIASES = {
    "wilson": "wilson",
    "bertha": "bertha",
    "pi-ai": "pi-ai",
    "piai": "pi-ai",
    "pi ai": "pi-ai",
    "mockingbird": "mockingbird",
    "errand-wolfe": "errand-wolfe",
    "errand wolfe": "errand-wolfe",
    "olesteamy": "olesteamy",
}


def parse_intent(text: str) -> Intent | None:
    lowered = re.sub(r"[^a-z0-9\s-]", " ", text.lower())
    lowered = re.sub(r"\s+", " ", lowered).strip()
    if not lowered:
        return None
    if "how is gamehendge" in lowered or "gamehendge doing" in lowered:
        return Intent("cluster_health")
    if "which monitored hosts are offline" in lowered or "hosts are offline" in lowered:
        return Intent("offline_hosts")
    if "inference providers" in lowered and "reachable" in lowered:
        return Intent("provider_reachability")
    if "how much storage" in lowered or "storage is available" in lowered:
        return Intent("storage", _extract_host(lowered))
    if "how much memory" in lowered or "memory is available" in lowered:
        return Intent("memory", _extract_host(lowered) or "bertha")
    if "cpu utilization" in lowered or "cpu usage" in lowered:
        return Intent("cpu", _extract_host(lowered) or "pi-ai")
    if lowered.startswith("is ") and " online" in lowered:
        return Intent("host_online", _extract_host(lowered))
    return None


def _extract_host(text: str) -> str | None:
    for alias, host in HOST_ALIASES.items():
        if alias in text:
            return host
    return None
