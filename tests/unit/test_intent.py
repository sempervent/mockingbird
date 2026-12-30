from __future__ import annotations

from mockingbird.conversation.intent import parse_intent
from mockingbird.integrations.answers import speak_intent
from mockingbird.integrations.prometheus import QueryResult


def test_parse_supported_requests() -> None:
    cluster = parse_intent("How is Gamehendge doing?")
    offline = parse_intent("Which monitored hosts are offline?")
    wilson = parse_intent("Is Wilson online?")
    memory = parse_intent("How much memory is available on Bertha?")
    cpu = parse_intent("What is the current CPU utilization on pi-ai?")
    storage = parse_intent("How much storage is available?")
    providers = parse_intent("Which inference providers are reachable?")
    assert cluster is not None and cluster.name == "cluster_health"
    assert offline is not None and offline.name == "offline_hosts"
    assert wilson is not None and wilson.host == "wilson"
    assert memory is not None and memory.name == "memory"
    assert cpu is not None and cpu.host == "pi-ai"
    assert storage is not None and storage.name == "storage"
    assert providers is not None and providers.name == "provider_reachability"
    assert parse_intent("tell me a joke") is None


def test_speak_offline_hosts() -> None:
    intent = parse_intent("Which monitored hosts are offline?")
    assert intent is not None
    result = QueryResult(
        "up_nodes",
        True,
        False,
        (
            {"metric": {"host": "wilson"}, "value": "0"},
            {"metric": {"host": "bertha"}, "value": "1"},
        ),
        "ok",
    )
    spoken = speak_intent(intent, result)
    assert "wilson" in spoken


def test_unavailable_telemetry() -> None:
    intent = parse_intent("How is Gamehendge doing?")
    assert intent is not None
    result = QueryResult("up_nodes", False, False, (), "down")
    assert "cannot reach" in speak_intent(intent, result)
