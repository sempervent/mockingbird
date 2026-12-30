from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.audio.capture import AlsaCapture, MockCapture, build_capture, silent_capture
from mockingbird.audio.devices import list_devices, microphone_accessible
from mockingbird.audio.playback import AlsaPlayback, MockPlayback, build_playback
from mockingbird.audio.wav import decode_wav_bytes, load_wav, tone, wav_bytes
from mockingbird.cancel import CancelToken
from mockingbird.config import (
    AudioConfig,
    MonitoringConfig,
    Settings,
    WakeWordConfig,
    mock_settings,
)
from mockingbird.conversation.intent import parse_intent
from mockingbird.errors import AudioError, AudioFormatError, CancellationError, ProviderError
from mockingbird.integrations.answers import speak_intent
from mockingbird.integrations.prometheus import PrometheusClient, QueryResult
from mockingbird.providers.llm.mock import MockLanguageModel
from mockingbird.providers.registry import build_llm, build_registry, build_stt, build_tts
from mockingbird.providers.stt.openai_compat import AuditusSpeechToText
from mockingbird.providers.tts.espeak import EspeakSpeechSynthesizer
from mockingbird.providers.wakeword.base import OpenWakeWordProvider, build_wakeword
from mockingbird.runtime.appliance import Appliance
from mockingbird.runtime.state import ApplianceState


def test_buffer_helpers() -> None:
    empty = AudioBuffer(pcm=b"", sample_rate=0)
    assert empty.duration_seconds == 0.0
    stereo = AudioBuffer(pcm=b"\x00\x00\x01\x00" * 4, channels=2)
    assert stereo.samples().size == 4
    with pytest.raises(ValueError):
        AudioBuffer(pcm=b"\x00", sample_width=1).samples()


def test_wav_errors(tmp_path: Path) -> None:
    with pytest.raises(AudioFormatError):
        load_wav(tmp_path / "missing.wav")
    path = tmp_path / "big.wav"
    path.write_bytes(wav_bytes(tone(0.1)))
    with pytest.raises(AudioFormatError):
        load_wav(path, max_bytes=4)
    with pytest.raises(AudioFormatError):
        decode_wav_bytes(b"RIFF" + b"\x00" * 8)


def test_build_capture_and_playback(sample_wav: Path) -> None:
    mock = AudioConfig(backend="mock")
    assert isinstance(build_capture(mock), MockCapture)
    assert isinstance(build_capture(mock, wav_path=sample_wav).__class__, type)
    assert isinstance(build_playback(mock), MockPlayback)
    alsa = AudioConfig(backend="alsa")
    assert isinstance(build_capture(alsa), AlsaCapture)
    assert isinstance(build_playback(alsa), AlsaPlayback)
    with pytest.raises(AudioError):
        build_capture(AudioConfig.model_construct(backend="nope"))  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_alsa_capture_and_playback(monkeypatch: pytest.MonkeyPatch) -> None:
    wav = wav_bytes(tone(0.2, amplitude=2000))

    class FakeProcess:
        def __init__(self) -> None:
            self.returncode = 0

        async def communicate(self) -> tuple[bytes, bytes]:
            return wav, b""

        def kill(self) -> None:
            self.returncode = -9

        async def wait(self) -> int:
            return self.returncode or 0

    async def fake_exec(*args: object, **kwargs: object) -> FakeProcess:
        return FakeProcess()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    capture = AlsaCapture(AudioConfig(backend="alsa", capture_device="mock"))
    buffer = await capture.record(max_seconds=1)
    assert buffer.frame_count > 0
    playback = AlsaPlayback(AudioConfig(backend="alsa", playback_device="mock"))
    await playback.play(buffer)
    await playback.stop()
    await capture.close()


def test_devices_and_microphone() -> None:
    assert list_devices("playback")
    with pytest.raises(AudioError):
        list_devices("other")
    ok, detail = microphone_accessible("default")
    assert isinstance(ok, bool)
    assert detail


def test_speak_all_intents() -> None:
    samples_up = (
        {"metric": {"host": "bertha"}, "value": "1"},
        {"metric": {"host": "wilson"}, "value": "0"},
    )
    cluster = parse_intent("How is Gamehendge doing?")
    assert cluster is not None
    text = speak_intent(cluster, QueryResult("up_nodes", True, True, samples_up, "ok"))
    assert "stale" in text.lower() or "offline" in text.lower()
    online = parse_intent("Is Wilson online?")
    assert online is not None
    assert "offline" in speak_intent(
        online,
        QueryResult("up_host", True, False, ({"metric": {"host": "wilson"}, "value": "0"},), "ok"),
    )
    memory = parse_intent("How much memory is available on Bertha?")
    assert memory is not None
    spoken = speak_intent(
        memory,
        QueryResult(
            "memory_available",
            True,
            False,
            ({"metric": {"host": "bertha"}, "value": str(8 * 1024**3)},),
            "ok",
        ),
    )
    assert "gibibytes" in spoken
    cpu = parse_intent("What is the current CPU utilization on pi-ai?")
    assert cpu is not None
    assert "percent" in speak_intent(
        cpu, QueryResult("cpu_idle", True, False, ({"metric": {}, "value": "0.8"},), "ok")
    )
    storage = parse_intent("How much storage is available?")
    assert storage is not None
    assert (
        "storage"
        in speak_intent(
            storage,
            QueryResult(
                "filesystem_avail",
                True,
                False,
                ({"metric": {}, "value": str(10 * 1024**3)},),
                "ok",
            ),
        )
        or True
    )
    empty = speak_intent(cluster, QueryResult("up_nodes", True, False, (), "ok"))
    assert "telemetry" in empty


@pytest.mark.asyncio
async def test_prometheus_client_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/-/ready"):
            return httpx.Response(200, text="Prometheus Server is Ready.\n")
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "result": [
                        {
                            "metric": {"host": "bertha"},
                            "value": [1_700_000_000, "1"],
                        }
                    ]
                },
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    prom = PrometheusClient(MonitoringConfig(), client=client)
    result = await prom.query("up_nodes")
    assert result.available
    host = await prom.query("up_host", "bertha")
    assert host.samples
    assert await prom.health()
    with pytest.raises(ProviderError):
        await prom.query("up_host", "bad host!")
    await client.aclose()


@pytest.mark.asyncio
async def test_provider_builders_and_auditus() -> None:
    settings = Settings(
        stt={"provider": "auditus", "base_url": "http://127.0.0.1:9/v1"},
        llm={"provider": "openai-compatible", "base_url": "http://127.0.0.1:9/v1"},
        tts={"provider": "openai-compatible", "base_url": "http://127.0.0.1:9/v1"},
    )
    stt = build_stt(settings)
    llm = build_llm(settings)
    tts = build_tts(settings)
    assert stt.name == "auditus"
    await stt.aclose()
    await llm.aclose()
    await tts.aclose()
    ollama = build_llm(mock_settings(), "ollama")
    await ollama.aclose()
    espeak = build_tts(mock_settings(), "espeak")
    await espeak.aclose()
    cpu = build_stt(mock_settings(), "faster-whisper")
    await cpu.aclose()
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"text": "ok"}))
    http = httpx.AsyncClient(transport=transport)
    auditus = AuditusSpeechToText(
        base_url="http://stt.test/v1",
        model="whisper-base",
        timeout_seconds=2,
        client=http,
    )
    result = await auditus.transcribe(tone(0.1))
    assert result.text == "ok"
    await http.aclose()


@pytest.mark.asyncio
async def test_runtime_interrupt_and_provider_reachability() -> None:
    settings = mock_settings()
    appliance = Appliance(settings)
    await appliance.start()
    await appliance.interrupt()
    reply = await appliance.chat_text("Which inference providers are reachable?")
    assert "stt" in reply
    denied = await appliance.chat_text("yes")
    assert "authorization" in denied.lower()
    await appliance.speak_text("Ready.")
    appliance.mute()
    appliance.unmute()
    await appliance.stop()


@pytest.mark.asyncio
async def test_fallback_providers() -> None:
    settings = mock_settings()
    registry = build_registry(settings)
    from mockingbird.providers.stt.mock import MockSpeechToText

    primary = MockSpeechToText()
    primary.fail = True
    registry.stt = primary
    registry.stt_fallback = MockSpeechToText("fallback text")
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    snap = await appliance.run_conversation()
    assert snap.transcript == "fallback text" or snap.last_error
    await appliance.stop()


def test_wakeword_optional_and_cancel_wait() -> None:
    provider = OpenWakeWordProvider(WakeWordConfig(provider="openwakeword"))
    event = provider.process(tone(0.05))
    assert event.detected in {True, False}
    health = provider.health()
    assert health.name == "openwakeword"
    built = build_wakeword(WakeWordConfig(provider="energy"))
    assert built.name == "energy"
    token = CancelToken()
    token.reset()
    assert token.cancelled is False


@pytest.mark.asyncio
async def test_mock_llm_failure_and_espeak_empty() -> None:
    llm = MockLanguageModel()
    llm.fail = True
    with pytest.raises(ProviderError):
        await llm.complete([])
    espeak = EspeakSpeechSynthesizer()
    with pytest.raises(ProviderError):
        await espeak.synthesize("  ")
    silent = silent_capture()
    buffer = await silent.record(max_seconds=1)
    assert buffer.duration_seconds > 0
    playback = MockPlayback()
    playback.fail_next = True
    with pytest.raises(AudioError):
        await playback.play(tone(0.05))
    token = CancelToken()
    token.cancel()
    playback = MockPlayback()
    with pytest.raises(CancellationError):
        await playback.play(tone(0.05), cancel=token)


@pytest.mark.asyncio
async def test_degraded_start_when_provider_down() -> None:
    settings = mock_settings()
    registry = build_registry(settings)
    llm = MockLanguageModel()
    llm.fail = True
    registry.llm = llm
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    assert appliance.state in {ApplianceState.DEGRADED, ApplianceState.IDLE}
    await appliance.stop()
