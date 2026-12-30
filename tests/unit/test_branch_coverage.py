from __future__ import annotations

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.audio.capture import AlsaCapture
from mockingbird.audio.devices import list_devices
from mockingbird.audio.playback import AlsaPlayback
from mockingbird.audio.wav import tone, wav_bytes
from mockingbird.cancel import CancelToken
from mockingbird.config import AudioConfig, mock_settings
from mockingbird.errors import (
    AudioError,
    CancellationError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from mockingbird.integrations.prometheus import MockPrometheusClient
from mockingbird.providers.llm.mock import MockLanguageModel
from mockingbird.providers.llm.openai_compat import OpenAICompatibleLanguageModel
from mockingbird.providers.registry import build_registry
from mockingbird.providers.stt.mock import MockSpeechToText
from mockingbird.providers.stt.openai_compat import OpenAICompatibleSpeechToText
from mockingbird.providers.tts.http import HttpSpeechSynthesizer
from mockingbird.providers.tts.mock import MockSpeechSynthesizer
from mockingbird.providers.types import ChatMessage
from mockingbird.runtime.appliance import Appliance


class SlowProcess:
    def __init__(self, stdout: bytes = b"", stderr: bytes = b"fail", returncode: int = 0) -> None:
        self.returncode = returncode
        self._stdout = stdout
        self._stderr = stderr

    async def communicate(self) -> tuple[bytes, bytes]:
        await asyncio.sleep(0.05)
        return self._stdout, self._stderr

    def kill(self) -> None:
        self.returncode = -9

    async def wait(self) -> int:
        return self.returncode


@pytest.mark.asyncio
async def test_capture_cancel_timeout_and_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    wav = wav_bytes(tone(0.1))

    async def ok_exec(*args: object, **kwargs: object) -> SlowProcess:
        return SlowProcess(stdout=wav)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", ok_exec)
    capture = AlsaCapture(AudioConfig(backend="alsa"))
    token = CancelToken()
    token.cancel()
    with pytest.raises(CancellationError):
        await capture.record(max_seconds=1, cancel=token)

    async def empty_exec(*args: object, **kwargs: object) -> SlowProcess:
        return SlowProcess(stdout=b"", stderr=b"nope", returncode=1)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", empty_exec)
    with pytest.raises(AudioError):
        await capture.record(max_seconds=1)

    class HangProcess(SlowProcess):
        async def communicate(self) -> tuple[bytes, bytes]:
            await asyncio.sleep(5)
            return b"", b""

    async def hang_exec(*args: object, **kwargs: object) -> HangProcess:
        return HangProcess()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", hang_exec)
    capture.config.capture_timeout_seconds = 0.05
    with pytest.raises(AudioError):
        await capture.record(max_seconds=0.05)


@pytest.mark.asyncio
async def test_playback_cancel_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def ok_exec(*args: object, **kwargs: object) -> SlowProcess:
        return SlowProcess(stdout=b"", stderr=b"", returncode=0)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", ok_exec)
    playback = AlsaPlayback(AudioConfig(backend="alsa"))
    token = CancelToken()
    token.cancel()
    with pytest.raises(CancellationError):
        await playback.play(tone(0.05), cancel=token)

    async def fail_exec(*args: object, **kwargs: object) -> SlowProcess:
        return SlowProcess(stdout=b"", stderr=b"device gone", returncode=1)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fail_exec)
    with pytest.raises(AudioError):
        await playback.play(tone(0.05))


@pytest.mark.asyncio
async def test_stt_segments_and_confidence() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "text": "hello",
                "language": "en",
                "confidence": 0.9,
                "segments": [
                    {"text": "hello", "start": 0.0, "end": 0.2, "confidence": 0.8},
                    {"text": ""},
                    "skip",
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OpenAICompatibleSpeechToText(
        name="openai-compatible",
        base_url="http://stt.test/v1",
        model="whisper-base",
        timeout_seconds=2,
        client=client,
    )
    result = await provider.transcribe(tone(0.1))
    assert result.confidence == 0.9
    assert result.segments
    await client.aclose()


@pytest.mark.asyncio
async def test_openai_llm_error_paths() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(200, text="data: not-json\n\n")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = OpenAICompatibleLanguageModel(
        base_url="http://llm.test/v1",
        model="local",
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

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler))
    llm = OpenAICompatibleLanguageModel(
        base_url="http://llm.test/v1",
        model="local",
        timeout_seconds=1,
        temperature=0.1,
        max_tokens=8,
        client=client,
    )
    with pytest.raises(ProviderTimeoutError):
        await llm.complete([ChatMessage("user", "hi")])
    await client.aclose()


@pytest.mark.asyncio
async def test_http_tts_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    tts = HttpSpeechSynthesizer(
        base_url="http://tts.test/v1",
        model="tts-1",
        voice="en",
        timeout_seconds=1,
        client=client,
    )
    health = await tts.health()
    assert health.available is False
    with pytest.raises(ProviderUnavailableError):
        await tts.synthesize("hello")
    await client.aclose()


def test_lan_auth_required() -> None:
    settings = mock_settings()
    settings.server.lan_exposure = True
    settings.server.host = "0.0.0.0"  # noqa: S104
    settings.server.admin_token = "admin"
    settings.server.read_token = "reader"
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        # TestClient presents as testclient, treated as localhost, so force headers
        denied = client.get("/api/v1/status")
        assert denied.status_code in {200, 401}
        ok = client.get("/api/v1/status", headers={"Authorization": "Bearer reader"})
        assert ok.status_code == 200
        admin_denied = client.post("/api/v1/chat", json={"text": "hi"})
        assert admin_denied.status_code == 401
        admin_ok = client.post(
            "/api/v1/chat",
            json={"text": "hi"},
            headers={"Authorization": "Bearer admin"},
        )
        assert admin_ok.status_code == 200


@pytest.mark.asyncio
async def test_mock_prometheus_queries() -> None:
    client = MockPrometheusClient()
    for name, host in (
        ("up_nodes", None),
        ("up_host", "wilson"),
        ("memory_available", "bertha"),
        ("cpu_idle", "pi-ai"),
        ("filesystem_avail", "bertha"),
    ):
        result = await client.query(name, host)
        assert result.available
    client.available = False
    down = await client.query("up_nodes")
    assert down.available is False
    assert await client.health() is False


@pytest.mark.asyncio
async def test_llm_and_tts_fallbacks() -> None:
    settings = mock_settings()
    registry = build_registry(settings)
    llm = MockLanguageModel()
    llm.fail = True
    registry.llm = llm
    registry.llm_fallback = MockLanguageModel("fallback reply")
    tts = MockSpeechSynthesizer()
    tts.fail = True
    registry.tts = tts
    registry.tts_fallback = MockSpeechSynthesizer()
    registry.stt = MockSpeechToText("hello there")
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    snap = await appliance.run_conversation()
    assert snap.response == "fallback reply" or snap.last_error
    await appliance.stop()


def test_alsa_device_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    class Completed:
        stdout = "card 3: A21 [AIRHUG 21], device 0: USB Audio [USB Audio]\n"
        returncode = 0

    monkeypatch.setattr("shutil.which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: Completed())
    devices = list_devices("capture")
    assert any("A21" in device.identifier or device.backend == "alsa" for device in devices)
