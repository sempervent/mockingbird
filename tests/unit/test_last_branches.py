from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest

from mockingbird.audio.capture import AlsaCapture
from mockingbird.audio.devices import list_devices, microphone_accessible
from mockingbird.audio.playback import AlsaPlayback, build_playback
from mockingbird.cancel import CancelToken
from mockingbird.cli import main
from mockingbird.config import AudioConfig, load_settings, mock_settings
from mockingbird.errors import (
    AudioError,
    CancellationError,
    ProviderError,
    ProviderUnavailableError,
)
from mockingbird.logging import log_event, setup_logging
from mockingbird.providers.llm.ollama import OllamaLanguageModel
from mockingbird.providers.llm.openai_compat import OpenAICompatibleLanguageModel
from mockingbird.providers.tts.espeak import EspeakSpeechSynthesizer
from mockingbird.providers.tts.http import HttpSpeechSynthesizer
from mockingbird.providers.types import ChatMessage
from mockingbird.runtime.appliance import Appliance


def test_env_and_cli_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load_settings(
        environ={
            "MOCKINGBIRD_PRIVACY__RETAIN_AUDIO": "false",
            "MOCKINGBIRD_SERVER__PORT": "8081",
            "MOCKINGBIRD_LLM__FALLBACK_PROVIDER": "mock",
        }
    )
    assert settings.server.port == 8081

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
                "--port",
                "18081",
            ]
        )
        == 0
    )


def test_devices_missing_binaries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: None)
    devices = list_devices("capture")
    assert any(device.backend == "mock" for device in devices)
    ok, detail = microphone_accessible("default")
    assert ok is False
    assert "arecord" in detail


@pytest.mark.asyncio
async def test_capture_close_and_playback_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    class Proc:
        def __init__(self) -> None:
            self.returncode = None

        async def communicate(self) -> tuple[bytes, bytes]:
            await asyncio.sleep(5)
            return b"", b""

        def kill(self) -> None:
            self.returncode = -9

        async def wait(self) -> int:
            return -9

    async def fake_exec(*args: object, **kwargs: object) -> Proc:
        return Proc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    capture = AlsaCapture(AudioConfig(backend="alsa", capture_timeout_seconds=0.05))
    hanging: Any = Proc()
    capture._process = hanging
    await capture.close()
    playback = AlsaPlayback(AudioConfig(backend="alsa"))
    playback._process = hanging
    await playback.stop()
    with pytest.raises(AudioError):
        build_playback(AudioConfig.model_construct(backend="nope"))  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_llm_cancel_and_empty() -> None:
    token = CancelToken()
    token.cancel()
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=""))
    )
    ollama = OllamaLanguageModel(
        base_url="http://ollama.test",
        model="qwen",
        timeout_seconds=1,
        temperature=0.1,
        max_tokens=4,
        client=client,
    )
    with pytest.raises(CancellationError):
        await ollama.complete([ChatMessage("user", "hi")], cancel=token)
    openai = OpenAICompatibleLanguageModel(
        base_url="http://llm.test/v1",
        model="local",
        timeout_seconds=1,
        temperature=0.1,
        max_tokens=4,
        client=client,
    )
    with pytest.raises(CancellationError):
        await openai.complete([ChatMessage("user", "hi")], cancel=token)
    await client.aclose()


@pytest.mark.asyncio
async def test_espeak_missing_and_http_tts_empty() -> None:
    tts = EspeakSpeechSynthesizer(binary="definitely-missing-espeak")
    health = await tts.health()
    assert health.available is False
    with pytest.raises(ProviderUnavailableError):
        await tts.synthesize("hello")
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(400, text="no"))
    )
    remote = HttpSpeechSynthesizer(
        base_url="http://tts.test/v1",
        model="tts",
        voice="en",
        timeout_seconds=1,
        client=client,
    )
    with pytest.raises(ProviderError):
        await remote.synthesize("")
    with pytest.raises(ProviderError):
        await remote.synthesize("hello")
    await client.aclose()


@pytest.mark.asyncio
async def test_runtime_degraded_speak_and_logging() -> None:
    appliance = Appliance(mock_settings())
    await appliance.start()
    await appliance.speak_text("Hello from idle.")
    logger = setup_logging()
    log_event(logger, "branch", duration_ms=1, provider="mock", outcome="ok", correlation_id="abc")
    await appliance.stop()
