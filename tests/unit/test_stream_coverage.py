from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from mockingbird.audio.capture import AlsaCapture, FileCapture, SoundDeviceCapture
from mockingbird.audio.playback import MockPlayback
from mockingbird.audio.wav import tone
from mockingbird.config import AudioConfig, mock_settings
from mockingbird.errors import AudioError, ProviderError
from mockingbird.integrations.prometheus import MockPrometheusClient
from mockingbird.providers.vad.energy import MockVad
from mockingbird.runtime.appliance import Appliance


class FakeStderr:
    def __init__(self, payload: bytes = b"") -> None:
        self.payload = payload

    async def read(self) -> bytes:
        return self.payload


class FakeStdout:
    def __init__(self, pcm: bytes) -> None:
        self.pcm = pcm
        self.offset = 0

    async def readexactly(self, size: int) -> bytes:
        if self.offset >= len(self.pcm):
            raise asyncio.IncompleteReadError(b"", size)
        chunk = self.pcm[self.offset : self.offset + size]
        self.offset += size
        if len(chunk) < size:
            raise asyncio.IncompleteReadError(chunk, size)
        return chunk


class StreamProcess:
    def __init__(self, pcm: bytes, stderr: bytes = b"ended") -> None:
        self.stdout = FakeStdout(pcm)
        self.stderr = FakeStderr(stderr)
        self.returncode = None

    def kill(self) -> None:
        self.returncode = -9

    async def wait(self) -> int:
        return self.returncode or 0


@pytest.mark.asyncio
async def test_file_capture_frames(sample_wav: Path) -> None:
    capture = FileCapture(sample_wav, max_bytes=1_000_000)
    frames = [frame async for frame in capture.frames(frame_ms=30)]
    assert frames


@pytest.mark.asyncio
async def test_alsa_stream_and_utterance(monkeypatch: pytest.MonkeyPatch) -> None:
    pcm = tone(0.4, amplitude=5000).pcm + tone(0.9, amplitude=0).pcm

    async def fake_exec(*args: object, **kwargs: object) -> StreamProcess:
        return StreamProcess(pcm)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")
    capture = AlsaCapture(AudioConfig(backend="alsa", max_utterance_seconds=2))
    frames = []
    async for frame in capture.frames(frame_ms=30):
        frames.append(frame)
        if len(frames) >= 3:
            await capture.close()
            break
    assert frames
    capture = AlsaCapture(AudioConfig(backend="alsa", max_utterance_seconds=2))
    buffer = await capture.record_utterance(
        max_seconds=2,
        vad=MockVad(),
        capture_timeout_seconds=1,
        frame_ms=30,
    )
    assert buffer.frame_count > 0


@pytest.mark.asyncio
async def test_alsa_stream_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: None)
    capture = AlsaCapture(AudioConfig(backend="alsa"))
    with pytest.raises(AudioError):
        async for _frame in capture.frames():
            pass

    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")

    async def boom(*args: object, **kwargs: object) -> StreamProcess:
        raise OSError("no device")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", boom)
    with pytest.raises(AudioError):
        async for _frame in capture.frames():
            pass


@pytest.mark.asyncio
async def test_sounddevice_missing() -> None:
    capture = SoundDeviceCapture(AudioConfig(backend="sounddevice"))
    with pytest.raises(AudioError):
        await capture.record(max_seconds=0.1)


@pytest.mark.asyncio
async def test_runtime_views_and_alsa_conversation(monkeypatch: pytest.MonkeyPatch) -> None:
    pcm = tone(0.3, amplitude=4000).pcm

    async def fake_exec(*args: object, **kwargs: object) -> StreamProcess:
        return StreamProcess(pcm)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")
    settings = mock_settings()
    settings.audio.backend = "alsa"
    settings.privacy.retain_conversations = True
    prometheus = MockPrometheusClient()
    appliance = Appliance(settings, prometheus=prometheus, playback=MockPlayback())
    appliance.registry.vad = MockVad()
    await appliance.start()
    snap = await appliance.run_conversation(trigger="ptt")
    assert snap.transcript
    history = appliance.history_view()
    assert history["enabled"] is True
    prometheus.available = False
    operations = await appliance.operations_view()
    assert operations["available"] is False
    await appliance.stop()


@pytest.mark.asyncio
async def test_idle_loop_muted_and_error() -> None:
    settings = mock_settings()
    settings.wakeword.provider = "mock"
    settings.wakeword.enabled = True
    appliance = Appliance(settings)
    await appliance.start()
    appliance.mute()
    await appliance.start_idle_loop()
    await asyncio.sleep(0.08)
    appliance.unmute()

    async def broken_read_frame(**kwargs):  # type: ignore[no-untyped-def]
        raise AudioError("stream failed")

    appliance.capture.read_frame = broken_read_frame  # type: ignore[method-assign]
    await asyncio.sleep(0.08)
    await appliance.stop()
    assert appliance.last_error


@pytest.mark.asyncio
async def test_operations_provider_error() -> None:
    settings = mock_settings()
    appliance = Appliance(settings)

    async def fail_query(name: str, host: str | None = None):  # type: ignore[no-untyped-def]
        raise ProviderError("down", provider="prometheus")

    appliance.prometheus.query = fail_query  # type: ignore[method-assign]
    view = await appliance.operations_view()
    assert view["available"] is False
