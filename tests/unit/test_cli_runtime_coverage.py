from __future__ import annotations

import sys
import types
from typing import Any

import httpx
import pytest

from mockingbird.audio.wav import tone
from mockingbird.cli import main
from mockingbird.config import MonitoringConfig, WakeWordConfig, mock_settings
from mockingbird.errors import ProviderError, ProviderUnavailableError
from mockingbird.integrations.prometheus import PrometheusClient
from mockingbird.providers.llm.ollama import OllamaLanguageModel
from mockingbird.providers.stt.faster_whisper import FasterWhisperSpeechToText
from mockingbird.providers.types import ChatMessage
from mockingbird.providers.wakeword.base import OpenWakeWordProvider
from mockingbird.runtime.appliance import Appliance


def test_cli_host_port_provider_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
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
                "127.0.0.1",
                "--port",
                "18080",
            ]
        )
        == 0
    )


def test_cli_listen_provider_override(sample_wav: Any) -> None:
    assert (
        main(
            [
                "--config",
                "config/mockingbird.mock.toml",
                "listen",
                "--file",
                str(sample_wav),
                "--provider",
                "mock",
            ]
        )
        == 0
    )


def test_cli_chat_quit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": "/quit")
    assert main(["--config", "config/mockingbird.mock.toml", "chat"]) == 0


def test_cli_serve(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeServer:
        def __init__(self, config: object) -> None:
            self.config = config

        async def serve(self) -> None:
            return None

    monkeypatch.setattr("uvicorn.Server", FakeServer)
    monkeypatch.setattr("uvicorn.Config", lambda *args, **kwargs: object())
    assert main(["--config", "config/mockingbird.mock.toml", "serve"]) == 0


@pytest.mark.asyncio
async def test_prometheus_error_paths() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "timeout" in str(request.url):
            raise httpx.TimeoutException("slow", request=request)
        return httpx.Response(500, text="nope")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    prom = PrometheusClient(MonitoringConfig(prometheus_url="http://prom.test"), client=client)
    with pytest.raises(ProviderError):
        await prom.query("up_nodes")
    assert await prom.health() is False
    await client.aclose()

    def bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    client = httpx.AsyncClient(transport=httpx.MockTransport(bad_json))
    prom = PrometheusClient(MonitoringConfig(prometheus_url="http://prom.test"), client=client)
    with pytest.raises(ProviderError):
        await prom.query("up_nodes")
    await client.aclose()

    def connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(connect))
    prom = PrometheusClient(MonitoringConfig(prometheus_url="http://prom.test"), client=client)
    with pytest.raises(ProviderUnavailableError):
        await prom.query("up_nodes")
    await client.aclose()


@pytest.mark.asyncio
async def test_ollama_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json\n")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = OllamaLanguageModel(
        base_url="http://ollama.test",
        model="qwen2.5:7b",
        timeout_seconds=2,
        temperature=0.1,
        max_tokens=8,
        client=client,
    )
    with pytest.raises(ProviderError):
        await llm.complete([ChatMessage("user", "hi")])
    health = await llm.health()
    assert health.available is False
    await client.aclose()


@pytest.mark.asyncio
async def test_faster_whisper_with_fake_module(monkeypatch: pytest.MonkeyPatch) -> None:
    class Segment:
        text = " hello "
        start = 0.0
        end = 0.2

    class Info:
        language = "en"

    class FakeModel:
        def __init__(self, *args: object, **kwargs: object) -> None:
            return None

        def transcribe(
            self, samples: object, language: str, beam_size: int
        ) -> tuple[list[Segment], Info]:
            return [Segment()], Info()

    module = types.SimpleNamespace(WhisperModel=FakeModel)
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    provider = FasterWhisperSpeechToText()
    result = await provider.transcribe(tone(0.2))
    assert "hello" in result.text
    health = await provider.health()
    assert health.available
    await provider.aclose()


def test_openwakeword_fake_module(monkeypatch: pytest.MonkeyPatch) -> None:
    class Model:
        HEY_JARVIS = "hey"

    class Features:
        def process_streaming(self, audio: bytes) -> list[bytes]:
            return [audio]

    class Engine:
        @classmethod
        def from_builtin(cls, model: object) -> Engine:
            return cls()

        def process_streaming(self, features: object) -> list[float]:
            return [0.9]

    module = types.SimpleNamespace(
        Model=Model,
        OpenWakeWord=Engine,
        OpenWakeWordFeatures=Features,
    )
    monkeypatch.setitem(sys.modules, "pyopen_wakeword", module)
    provider = OpenWakeWordProvider(WakeWordConfig(provider="openwakeword", threshold=0.5))
    event = provider.process(tone(0.05))
    assert event.detected is True
    assert provider.health().available is True


@pytest.mark.asyncio
async def test_runtime_file_conversation(sample_wav: Any) -> None:
    appliance = Appliance(mock_settings())
    await appliance.start()
    snap = await appliance.run_conversation(wav_path=sample_wav, trigger="cli")
    assert snap.state == "IDLE"
    await appliance.stop()
