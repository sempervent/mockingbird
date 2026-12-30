from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.api.auth import RateLimiter
from mockingbird.audio.buffer import concat_buffers
from mockingbird.audio.capture import MockCapture
from mockingbird.audio.wav import tone
from mockingbird.config import WakeWordConfig, mock_settings
from mockingbird.providers.registry import build_registry
from mockingbird.runtime.appliance import Appliance


def test_concat_buffers() -> None:
    joined = concat_buffers([tone(0.05), tone(0.05)])
    assert joined.duration_seconds == pytest.approx(0.1, abs=0.02)
    empty = concat_buffers([])
    assert empty.pcm == b""


@pytest.mark.asyncio
async def test_mock_frames_and_default_utterance() -> None:
    capture = MockCapture(tone(0.09))
    frames = [frame async for frame in capture.frames(frame_ms=30)]
    assert frames
    settings = mock_settings()
    appliance = Appliance(settings)
    buffer = await capture.record_utterance(
        max_seconds=1,
        vad=appliance.registry.vad,
        capture_timeout_seconds=1,
    )
    assert buffer.frame_count > 0


@pytest.mark.asyncio
async def test_idle_loop_wakeword_runs_conversation() -> None:
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(provider="mock", enabled=True)
    settings.runtime.idle_listen = True
    registry = build_registry(settings)
    appliance = Appliance(settings, registry=registry)
    await appliance.start()
    await appliance.start_idle_loop()
    for _ in range(40):
        if appliance.transcript:
            break
        await asyncio.sleep(0.05)
    await appliance.stop()
    assert appliance.transcript
    assert appliance.response


@pytest.mark.asyncio
async def test_conversation_timeout() -> None:
    settings = mock_settings()
    settings.runtime.conversation_timeout_seconds = 0.01
    appliance = Appliance(settings)
    await appliance.start()

    async def slow_record(**kwargs):  # type: ignore[no-untyped-def]
        await asyncio.sleep(0.2)
        return tone(0.1)

    appliance.capture.record = slow_record  # type: ignore[method-assign]
    snap = await appliance.run_conversation()
    await appliance.stop()
    assert snap.last_error == "conversation timed out"


def test_rate_limiter_and_secondary_views() -> None:
    limiter = RateLimiter(1)
    assert limiter.allow("a")
    assert limiter.allow("a") is False
    settings = mock_settings()
    settings.server.rate_limit_per_minute = 1000
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        history = client.get("/api/v1/history")
        assert history.status_code == 200
        assert history.json()["enabled"] is False
        operations = client.get("/api/v1/operations")
        assert operations.status_code == 200
        errands = client.get("/api/v1/errands")
        assert errands.json()["available"] is False
        notes = client.get("/api/v1/notifications")
        assert "queued" in notes.json()
        audio = client.get("/api/v1/audio")
        assert audio.json()["backend"] == "mock"
        diagnostics = client.get("/api/v1/diagnostics")
        body = diagnostics.json()
        assert body["config"]["server"]["admin_token"] in {None, "***"}
        page = client.get("/")
        assert "Mockingbird" in page.text
        assert "Home" in page.text
        assert "Shopping" in page.text


def test_rate_limit_middleware() -> None:
    settings = mock_settings()
    settings.server.rate_limit_per_minute = 1
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        first = client.get("/api/v1/status")
        second = client.get("/api/v1/status")
        assert first.status_code == 200
        assert second.status_code == 429
