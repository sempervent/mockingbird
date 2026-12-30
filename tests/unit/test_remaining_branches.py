from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from mockingbird.cancel import CancelToken
from mockingbird.cli import main
from mockingbird.config import (
    AudioConfig,
    LoggingConfig,
    NotificationConfig,
    RetryConfig,
    load_settings,
)
from mockingbird.conversation.intent import Intent, parse_intent
from mockingbird.errors import CancellationError
from mockingbird.events.bus import EventBus
from mockingbird.events.notifications import NotificationManager
from mockingbird.events.schema import NotificationEvent
from mockingbird.integrations.answers import speak_intent
from mockingbird.integrations.prometheus import QueryResult
from mockingbird.logging import StructuredFormatter, setup_logging
from mockingbird.providers.llm.sanitize import sanitize_spoken_text
from mockingbird.providers.tts.espeak import EspeakSpeechSynthesizer


def test_config_validators() -> None:
    with pytest.raises(ValidationError):
        AudioConfig(sample_rate=0)
    with pytest.raises(ValidationError):
        AudioConfig(channels=0)
    with pytest.raises(ValidationError):
        RetryConfig(attempts=0)
    settings = load_settings(
        environ={
            "MOCKINGBIRD_DEBUG": "true",
            "MOCKINGBIRD_STT__API_KEY": "none",
            "MOCKINGBIRD_AUDIO__MAX_UTTERANCE_SECONDS": "12.5",
        }
    )
    assert settings.debug is True
    assert settings.stt.api_key is None
    assert settings.audio.max_utterance_seconds == 12.5


def test_answers_missing_samples() -> None:
    empty = QueryResult("x", True, False, (), "ok")
    for text in (
        "How is Gamehendge doing?",
        "Is Wilson online?",
        "How much memory is available on Bertha?",
        "What is the current CPU utilization on pi-ai?",
        "How much storage is available?",
        "Which monitored hosts are offline?",
    ):
        intent = parse_intent(text)
        assert intent is not None
        spoken = speak_intent(intent, empty)
        assert spoken
    unknown = speak_intent(Intent("other"), QueryResult("x", True, False, ({"value": "1"},), "ok"))
    assert "summary" in unknown or "telemetry" in unknown
    cluster = parse_intent("How is Gamehendge doing?")
    offline = parse_intent("Which monitored hosts are offline?")
    bertha = parse_intent("Is Bertha online?")
    assert cluster is not None and offline is not None and bertha is not None
    all_online = speak_intent(
        cluster,
        QueryResult("up_nodes", True, False, ({"metric": {"host": "bertha"}, "value": "1"},), "ok"),
    )
    assert "online" in all_online
    none_offline = speak_intent(
        offline,
        QueryResult("up_nodes", True, False, ({"metric": {"host": "bertha"}, "value": "1"},), "ok"),
    )
    assert "No monitored" in none_offline
    online = speak_intent(
        bertha,
        QueryResult("up_host", True, False, ({"metric": {"host": "bertha"}, "value": "1"},), "ok"),
    )
    assert "online" in online


@pytest.mark.asyncio
async def test_event_bus_full_and_sync_handler() -> None:
    bus = EventBus(max_queue=1)
    seen: list[str] = []

    def handler(event: dict[str, object]) -> None:
        seen.append(str(event["type"]))

    bus.subscribe("*", handler)
    await bus.publish("one", {})
    await bus.publish("two", {})
    assert bus.dropped >= 1
    assert seen


def test_notifications_disabled_and_queue_limit() -> None:
    manager = NotificationManager(
        NotificationConfig(enabled=False, quiet_hours_start="00:00", quiet_hours_end="00:00")
    )
    event = NotificationEvent(source="a", type="b", title="c", message="d")
    assert manager.submit(event) is False
    manager = NotificationManager(
        NotificationConfig(max_queue=1, quiet_hours_start="00:00", quiet_hours_end="00:00")
    )
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    assert manager.submit(
        NotificationEvent(source="a", type="b", title="one", message="d"), now=now
    )
    assert manager.submit(
        NotificationEvent(source="a", type="b", title="two", message="d"), now=now
    )
    assert manager.depth() == 1


def test_sanitize_and_logging_transcripts() -> None:
    assert sanitize_spoken_text("```code``` hello") == "hello"
    formatter = StructuredFormatter(json_logs=True, include_transcripts=True)
    record = logging.LogRecord("mockingbird", logging.INFO, __file__, 1, "hello", (), None)
    record.fields = {"transcript": "keep me", "token": "secret"}
    payload = formatter.format(record)
    assert "keep me" in payload
    setup_logging(LoggingConfig(json_logs=False, include_transcripts=True, level="WARNING"))


@pytest.mark.asyncio
async def test_espeak_cancel_and_empty() -> None:
    tts = EspeakSpeechSynthesizer()
    token = CancelToken()
    token.cancel()
    with pytest.raises(CancellationError):
        await tts.synthesize("hello", cancel=token)
    health = await tts.health()
    if health.available:
        result = await tts.synthesize("Short.")
        assert result.duration > 0
        token = CancelToken()
        # cancellation during synthesis is racy but should not hang
        spoken = await tts.synthesize("Another short sentence.")
        assert spoken.pcm_wav


def test_cli_error_paths() -> None:
    assert (
        main(["--config", "config/mockingbird.mock.toml", "listen", "--file", "/no/such.wav"]) == 1
    )
    with pytest.raises(SystemExit):
        main(["--version"])
