from __future__ import annotations

import pytest

from mockingbird.audio.playback import MockPlayback
from mockingbird.config import mock_settings
from mockingbird.errors import AudioError
from mockingbird.events.schema import NotificationEvent
from mockingbird.providers.llm.mock import MockLanguageModel
from mockingbird.providers.registry import build_registry
from mockingbird.providers.stt.mock import MockSpeechToText
from mockingbird.runtime.appliance import Appliance
from mockingbird.runtime.state import ApplianceState


@pytest.mark.integration
@pytest.mark.asyncio
async def test_simulated_conversation_returns_to_idle() -> None:
    settings = mock_settings()
    appliance = Appliance(settings)
    await appliance.start()
    snap = await appliance.simulate()
    assert snap.state == "IDLE"
    assert snap.transcript
    assert snap.response
    await appliance.stop()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mute_blocks_conversation(appliance: Appliance) -> None:
    await appliance.start()
    appliance.mute()
    with pytest.raises(AudioError):
        await appliance.run_conversation()
    appliance.unmute()
    await appliance.stop()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_provider_failure_does_not_kill_runtime() -> None:
    settings = mock_settings()
    registry = build_registry(settings)
    registry.stt = MockSpeechToText()
    registry.stt.fail = True
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    snap = await appliance.run_conversation()
    assert snap.last_error
    assert appliance.state in {ApplianceState.IDLE, ApplianceState.DEGRADED}
    await appliance.stop()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_half_duplex_playback_flag() -> None:
    settings = mock_settings()
    playback = MockPlayback()
    appliance = Appliance(settings, playback=playback)
    await appliance.start()
    await appliance.speak_text("I am Mockingbird. Gamehendge is listening.")
    assert playback.played
    assert playback.playing is False
    await appliance.stop()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_infrastructure_intent_uses_mock_prometheus() -> None:
    settings = mock_settings()
    registry = build_registry(settings)
    registry.stt = MockSpeechToText("Which monitored hosts are offline?")
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    snap = await appliance.simulate()
    assert "wilson" in snap.response.lower() or "offline" in snap.response.lower()
    await appliance.stop()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_chat_and_notification() -> None:
    appliance = Appliance(mock_settings())
    await appliance.start()
    reply = await appliance.chat_text("Hello")
    assert reply
    event = NotificationEvent(
        source="wilson",
        type="build.completed",
        title="Build finished",
        message="The ARM64 compilation has completed.",
        priority="urgent",
    )
    accepted = await appliance.handle_notification(event)
    assert accepted
    await appliance.stop()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_recovery_after_llm_failure() -> None:
    settings = mock_settings()
    registry = build_registry(settings)
    llm = MockLanguageModel()
    llm.fail = True
    registry.llm = llm
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    snap = await appliance.run_conversation()
    assert snap.last_error
    llm.fail = False
    snap = await appliance.run_conversation()
    assert snap.state == "IDLE"
    await appliance.stop()
