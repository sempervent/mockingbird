from __future__ import annotations

import io
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.audio.capture import AlsaCapture
from mockingbird.audio.wav import decode_wav_bytes, tone
from mockingbird.cli import main
from mockingbird.config import AudioConfig, mock_settings
from mockingbird.conversation.authorization import reject_unauthorized_action
from mockingbird.conversation.intent import Intent
from mockingbird.errors import AudioFormatError, AuthorizationError, MockingbirdError, ProviderError
from mockingbird.integrations.prometheus import MockPrometheusClient, QueryResult
from mockingbird.providers.vad.energy import EnergyVad
from mockingbird.providers.wakeword.base import EnergyWakeWord
from mockingbird.runtime.appliance import Appliance
from mockingbird.runtime.state import ApplianceState


def test_simulate_identifies_mock_providers(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", "config/mockingbird.mock.toml", "simulate"]) == 0
    payload = capsys.readouterr().out
    assert '"simulated": true' in payload
    assert '"stt": "mock"' in payload
    assert '"llm": "mock"' in payload
    assert '"tts": "mock"' in payload
    assert "Simulated telemetry:" in payload


def test_sse_and_missing_ui(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    settings = mock_settings()
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client, client.stream("GET", "/api/v1/events") as response:
        assert response.status_code == 200
        chunk = next(response.iter_bytes())
        assert b"data:" in chunk
    monkeypatch.setattr("mockingbird.api.app.UI_DIR", tmp_path)
    missing = create_app(settings, appliance)
    with TestClient(missing) as client:
        assert client.get("/").status_code == 404


def test_lan_sse_requires_read_token() -> None:
    settings = mock_settings()
    settings.server.lan_exposure = True
    settings.server.read_token = "reader"
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        denied = client.get("/api/v1/events")
        assert denied.status_code == 401
        with client.stream(
            "GET",
            "/api/v1/events",
            headers={"Authorization": "Bearer reader"},
        ) as allowed:
            assert allowed.status_code == 200
            chunk = next(allowed.iter_bytes())
            assert b"data:" in chunk


def test_request_body_limit_without_trusting_only_content_length() -> None:
    settings = mock_settings()
    settings.server.max_request_bytes = 8
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        response = client.post("/api/v1/chat", json={"text": "this body is too large"})
        assert response.status_code == 413
        invalid = client.post(
            "/api/v1/chat",
            content=b'{"text":"ok"}',
            headers={"content-type": "application/json", "content-length": "nope"},
        )
        assert invalid.status_code == 400


def test_non_localhost_bind_requires_explicit_lan_exposure(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeServer:
        def __init__(self, config: object) -> None:
            self.config = config

        async def serve(self) -> None:
            return None

    monkeypatch.setattr("uvicorn.Server", FakeServer)
    monkeypatch.setattr("uvicorn.Config", lambda *args, **kwargs: object())
    assert (
        main(
            [
                "--config",
                "config/mockingbird.mock.toml",
                "serve",
                "--host",
                "192.168.1.10",
            ]
        )
        == 2
    )


def test_energy_trigger_is_not_lexical() -> None:
    trigger = EnergyWakeWord(threshold=1000, cooldown_seconds=10)
    first = trigger.process(tone(0.05, amplitude=4000))
    second = trigger.process(tone(0.05, amplitude=4000))
    quiet = trigger.process(tone(0.05, amplitude=0))
    assert first.detected is True
    assert first.phrase == "energy"
    assert second.detected is False
    assert quiet.detected is False
    assert "not a trained wake word" in trigger.health().detail


def test_wav_rejects_non_wav_suffix(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("not audio", encoding="utf-8")
    from mockingbird.audio.wav import load_wav

    with pytest.raises(AudioFormatError):
        load_wav(path)


def test_unsupported_sample_width() -> None:
    payload = io.BytesIO()
    with wave.open(payload, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(3)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00\x00" * 16)
    with pytest.raises(AudioFormatError):
        decode_wav_bytes(payload.getvalue())


@pytest.mark.asyncio
async def test_alsa_utterance_timeout_and_max(monkeypatch: pytest.MonkeyPatch) -> None:
    speech = tone(0.05, amplitude=0).pcm

    class FakeStdout:
        def __init__(self) -> None:
            self.reads = 0

        async def readexactly(self, size: int) -> bytes:
            self.reads += 1
            return speech[:size].ljust(size, b"\x00")

    class FakeStderr:
        async def read(self) -> bytes:
            return b""

    class FakeProcess:
        def __init__(self) -> None:
            self.stdout = FakeStdout()
            self.stderr = FakeStderr()
            self.returncode = None

        def kill(self) -> None:
            self.returncode = -9

        async def wait(self) -> int:
            return -9

    async def fake_exec(*args: object, **kwargs: object) -> FakeProcess:
        return FakeProcess()

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)
    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")
    capture = AlsaCapture(AudioConfig(backend="alsa", max_upload_bytes=10_000_000))
    vad = EnergyVad(threshold=10_000, silence_seconds=0.8, min_speech_seconds=0.25)
    buffer = await capture.record_utterance(
        max_seconds=0.09,
        vad=vad,
        capture_timeout_seconds=0.06,
        frame_ms=30,
    )
    assert buffer.frame_count > 0


@pytest.mark.asyncio
async def test_mock_telemetry_is_labeled_simulated() -> None:
    settings = mock_settings()
    appliance = Appliance(settings)
    await appliance.start()
    snap = await appliance.run_conversation()
    await appliance.stop()
    assert snap.state == "IDLE"
    assert "simulated" in snap.response.lower()


@pytest.mark.asyncio
async def test_runtime_mute_lock_interrupt_and_live_telemetry() -> None:
    settings = mock_settings()
    settings.runtime.demo_mode = False
    appliance = Appliance(settings)
    await appliance.start()
    appliance.mute()
    appliance.mute()
    appliance.unmute()
    appliance.unmute()
    await appliance.interrupt()

    await appliance._lock.acquire()
    try:
        with pytest.raises(MockingbirdError, match="already active"):
            await appliance.run_conversation()
    finally:
        appliance._lock.release()

    class DownPrometheus(MockPrometheusClient):
        async def query(self, name: str, host: str | None = None) -> QueryResult:
            raise ProviderError("prometheus unavailable", provider="prometheus")

    appliance.prometheus = DownPrometheus()
    unavailable = await appliance._answer_intent(Intent("cluster_health"))
    assert "cannot reach" in unavailable.lower()

    class LivePrometheus(MockPrometheusClient):
        async def query(self, name: str, host: str | None = None) -> QueryResult:
            samples = ({"metric": {"host": "bertha"}, "timestamp": 0.0, "value": "1"},)
            return QueryResult(name, True, False, samples, "1 samples")

    appliance.prometheus = LivePrometheus()
    live = await appliance._answer_intent(Intent("cluster_health"))
    assert not live.lower().startswith("simulated telemetry:")
    await appliance.stop()


def test_tool_proposal_is_rejected() -> None:
    with pytest.raises(AuthorizationError, match="tool proposals"):
        reject_unauthorized_action("please emit a tool_call")


@pytest.mark.asyncio
async def test_muted_state_blocks_listen_transition() -> None:
    settings = mock_settings()
    appliance = Appliance(settings)
    await appliance.start()
    appliance._transition(ApplianceState.MUTED)
    appliance.muted = False
    snap = await appliance.run_conversation()
    await appliance.stop()
    assert snap.last_error is not None
    assert "muted" in snap.last_error
