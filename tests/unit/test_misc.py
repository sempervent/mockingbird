from __future__ import annotations

import pytest

from mockingbird.audio.devices import list_devices
from mockingbird.audio.wav import tone
from mockingbird.config import VadConfig
from mockingbird.conversation.session import ConversationSession
from mockingbird.providers.stt.faster_whisper import FasterWhisperSpeechToText
from mockingbird.providers.types import ChatMessage
from mockingbird.providers.vad.energy import SileroVad


def test_session_bounds_history() -> None:
    session = ConversationSession("sys", max_turns=1)
    session.add_user("one")
    session.add_assistant("two")
    session.add_user("three")
    session.add_assistant("four")
    history = session.history_for_model()
    assert history[0] == ChatMessage("system", "sys")
    assert len(history) <= 3
    session.clear()
    assert session.messages == []


def test_list_devices_includes_mock() -> None:
    capture = list_devices("capture")
    playback = list_devices("playback")
    assert any(device.identifier == "mock" for device in capture)
    assert any(device.identifier == "mock" for device in playback)


@pytest.mark.asyncio
async def test_faster_whisper_health_without_extra() -> None:
    provider = FasterWhisperSpeechToText()
    health = await provider.health()
    assert health.name == "faster-whisper"
    await provider.aclose()


def test_silero_falls_back_to_energy() -> None:
    vad = SileroVad(VadConfig(provider="silero"))
    decision = vad.process(tone(0.05, amplitude=5000))
    assert decision.rms >= 0
    vad.reset()
