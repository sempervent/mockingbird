"""Turn allow-listed telemetry into spoken answers."""

from __future__ import annotations

from mockingbird.conversation.intent import Intent
from mockingbird.integrations.prometheus import QueryResult


def speak_intent(intent: Intent, result: QueryResult) -> str:
    if not result.available:
        return "I cannot reach Gamehendge telemetry right now."
    prefix = "The latest telemetry looks stale. " if result.stale else ""
    if intent.name == "cluster_health":
        online = [
            s["metric"].get("host", "unknown") for s in result.samples if s.get("value") == "1"
        ]
        offline = [
            s["metric"].get("host", "unknown") for s in result.samples if s.get("value") != "1"
        ]
        if not result.samples:
            return prefix + "I do not have host telemetry."
        if offline:
            return prefix + (
                f"{len(online)} monitored hosts are online. Offline: {', '.join(offline)}."
            )
        return prefix + f"All {len(online)} monitored hosts are online."
    if intent.name == "offline_hosts":
        offline = [
            s["metric"].get("host", "unknown") for s in result.samples if s.get("value") != "1"
        ]
        if not offline:
            return prefix + "No monitored hosts are offline."
        return prefix + "Offline hosts: " + ", ".join(offline) + "."
    if intent.name == "host_online":
        if not result.samples:
            return prefix + f"I have no telemetry for {intent.host}."
        online = result.samples[0].get("value") == "1"
        state = "online" if online else "offline"
        return prefix + f"{intent.host} is {state}."
    if intent.name == "memory":
        if not result.samples:
            return prefix + f"I have no memory telemetry for {intent.host}."
        raw = float(result.samples[0]["value"])
        gib = raw / (1024**3)
        return prefix + f"{intent.host} has about {gib:.1f} gibibytes of memory available."
    if intent.name == "cpu":
        if not result.samples:
            return prefix + f"I have no CPU telemetry for {intent.host}."
        idle = float(result.samples[0]["value"])
        utilization = max(0.0, min(100.0, (1.0 - idle) * 100.0))
        return prefix + f"{intent.host} CPU utilization is about {utilization:.0f} percent."
    if intent.name == "storage":
        if not result.samples:
            return prefix + "I have no storage telemetry."
        total = sum(float(sample["value"]) for sample in result.samples)
        gib = total / (1024**3)
        target = intent.host or "the monitored hosts"
        return prefix + f"{target} has about {gib:.1f} gibibytes of filesystem space available."
    return prefix + "I retrieved telemetry, but I do not have a spoken summary for that request."
