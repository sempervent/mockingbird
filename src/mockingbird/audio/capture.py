"""Audio capture adapters."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

from mockingbird.audio.analysis import enforce_duration, enforce_size
from mockingbird.audio.buffer import CANONICAL_RATE, AudioBuffer, concat_buffers
from mockingbird.audio.wav import decode_wav_bytes, load_wav, silence, tone
from mockingbird.cancel import CancelToken
from mockingbird.config import AudioConfig
from mockingbird.errors import AudioError, CancellationError
from mockingbird.providers.types import VadDecision


class VadLike(Protocol):
    def reset(self) -> None: ...

    def process(self, frame: AudioBuffer) -> VadDecision: ...


class CaptureAdapter:
    def __init__(self) -> None:
        self.stream_active = False

    async def record(
        self,
        *,
        max_seconds: float,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        raise NotImplementedError

    async def frames(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[AudioBuffer]:
        buffer = await self.record(max_seconds=max(frame_ms / 1000.0, 0.03), cancel=cancel)
        yield buffer

    async def start_stream(self, *, frame_ms: int = 30) -> None:
        self.stream_active = True

    async def read_frame(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        if cancel is not None:
            cancel.raise_if_cancelled()
        frames = self.frames(frame_ms=frame_ms, cancel=cancel)
        try:
            return await frames.__anext__()
        except StopAsyncIteration:
            return silence(frame_ms / 1000.0)

    async def record_utterance(
        self,
        *,
        max_seconds: float,
        vad: VadLike,
        capture_timeout_seconds: float,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
        preroll: AudioBuffer | None = None,
        keep_stream: bool = False,
    ) -> AudioBuffer:
        recorded = await self.record(max_seconds=max_seconds, cancel=cancel)
        if preroll is None or not preroll.pcm:
            return recorded
        return concat_buffers([preroll, recorded])

    async def close(self) -> None:
        self.stream_active = False
        return None


class MockCapture(CaptureAdapter):
    def __init__(self, fixture: AudioBuffer | None = None) -> None:
        super().__init__()
        self.fixture = fixture or tone(0.6, frequency=220.0, amplitude=4000)
        self._stream_offset = 0
        self._frame_ms = 30

    async def record(
        self,
        *,
        max_seconds: float,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        if cancel is not None:
            cancel.raise_if_cancelled()
        await asyncio.sleep(0)
        duration = min(self.fixture.duration_seconds, max_seconds)
        frames = int(duration * self.fixture.sample_rate)
        pcm = self.fixture.pcm[: frames * self.fixture.sample_width]
        return AudioBuffer(pcm=pcm, sample_rate=self.fixture.sample_rate)

    async def frames(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[AudioBuffer]:
        frame_bytes = max(2, int(self.fixture.sample_rate * frame_ms / 1000.0) * 2)
        pcm = self.fixture.pcm or (b"\x00\x00" * 16)
        offset = 0
        while offset < len(pcm):
            if cancel is not None:
                cancel.raise_if_cancelled()
            chunk = pcm[offset : offset + frame_bytes]
            if len(chunk) < frame_bytes:
                chunk = chunk + (b"\x00" * (frame_bytes - len(chunk)))
            yield AudioBuffer(pcm=chunk, sample_rate=self.fixture.sample_rate)
            offset += frame_bytes
            await asyncio.sleep(0)

    async def start_stream(self, *, frame_ms: int = 30) -> None:
        self.stream_active = True
        self._stream_offset = 0
        self._frame_ms = frame_ms

    async def read_frame(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        if cancel is not None:
            cancel.raise_if_cancelled()
        if not self.stream_active:
            await self.start_stream(frame_ms=frame_ms)
        frame_bytes = max(2, int(self.fixture.sample_rate * frame_ms / 1000.0) * 2)
        pcm = self.fixture.pcm or (b"\x00\x00" * 16)
        if self._stream_offset >= len(pcm):
            await asyncio.sleep(0)
            return AudioBuffer(pcm=b"\x00" * frame_bytes, sample_rate=self.fixture.sample_rate)
        chunk = pcm[self._stream_offset : self._stream_offset + frame_bytes]
        self._stream_offset += frame_bytes
        if len(chunk) < frame_bytes:
            chunk = chunk + (b"\x00" * (frame_bytes - len(chunk)))
        await asyncio.sleep(0)
        return AudioBuffer(pcm=chunk, sample_rate=self.fixture.sample_rate)

    async def close(self) -> None:
        self.stream_active = False
        self._stream_offset = 0


class FileCapture(CaptureAdapter):
    def __init__(self, path: Path, *, max_bytes: int) -> None:
        super().__init__()
        self.path = path
        self.max_bytes = max_bytes
        self._pcm = b""
        self._stream_offset = 0
        self._sample_rate = 16000
        self._channels = 1
        self._sample_width = 2

    async def record(
        self,
        *,
        max_seconds: float,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        if cancel is not None:
            cancel.raise_if_cancelled()
        buffer = load_wav(self.path, max_bytes=self.max_bytes)
        enforce_duration(buffer, max_seconds)
        return buffer

    async def frames(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[AudioBuffer]:
        buffer = await self.record(max_seconds=3600, cancel=cancel)
        frame_bytes = max(2, int(buffer.sample_rate * frame_ms / 1000.0) * 2)
        offset = 0
        while offset < len(buffer.pcm):
            chunk = buffer.pcm[offset : offset + frame_bytes]
            yield AudioBuffer(
                pcm=chunk,
                sample_rate=buffer.sample_rate,
                channels=buffer.channels,
                sample_width=buffer.sample_width,
            )
            offset += frame_bytes
            await asyncio.sleep(0)

    async def start_stream(self, *, frame_ms: int = 30) -> None:
        buffer = await self.record(max_seconds=3600)
        self._pcm = buffer.pcm
        self._sample_rate = buffer.sample_rate
        self._channels = buffer.channels
        self._sample_width = buffer.sample_width
        self._stream_offset = 0
        self.stream_active = True

    async def read_frame(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        if cancel is not None:
            cancel.raise_if_cancelled()
        if not self.stream_active:
            await self.start_stream(frame_ms=frame_ms)
        frame_bytes = max(2, int(self._sample_rate * frame_ms / 1000.0) * self._channels * 2)
        if self._stream_offset >= len(self._pcm):
            return AudioBuffer(
                pcm=b"\x00" * frame_bytes,
                sample_rate=self._sample_rate,
                channels=self._channels,
                sample_width=self._sample_width,
            )
        chunk = self._pcm[self._stream_offset : self._stream_offset + frame_bytes]
        self._stream_offset += frame_bytes
        if len(chunk) < frame_bytes:
            chunk = chunk + (b"\x00" * (frame_bytes - len(chunk)))
        await asyncio.sleep(0)
        return AudioBuffer(
            pcm=chunk,
            sample_rate=self._sample_rate,
            channels=self._channels,
            sample_width=self._sample_width,
        )

    async def close(self) -> None:
        self.stream_active = False
        self._pcm = b""
        self._stream_offset = 0


class AlsaCapture(CaptureAdapter):
    def __init__(self, config: AudioConfig) -> None:
        super().__init__()
        self.config = config
        self._process: asyncio.subprocess.Process | None = None
        self._frame_ms = 30

    async def record(
        self,
        *,
        max_seconds: float,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        binary = shutil.which("arecord")
        if binary is None:
            raise AudioError("arecord is not installed")
        timeout = min(max_seconds, self.config.capture_timeout_seconds)
        args = [
            binary,
            "-D",
            self.config.capture_device,
            "-f",
            "S16_LE",
            "-r",
            str(self.config.sample_rate or CANONICAL_RATE),
            "-c",
            str(self.config.channels),
            "-t",
            "wav",
            "-d",
            str(max(1, int(timeout))),
        ]
        try:
            self._process = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise AudioError(f"failed to start capture: {exc}") from exc
        try:
            stdout, stderr = await _communicate_with_cancel(
                self._process,
                limit_seconds=timeout + 2.0,
                cancel=cancel,
            )
        finally:
            self._process = None
        if not stdout:
            detail = stderr.decode("utf-8", errors="replace").strip() or "empty capture"
            raise AudioError(f"capture failed: {detail}")
        enforce_size(stdout, self.config.max_upload_bytes)
        buffer = decode_wav_bytes(stdout)
        enforce_duration(buffer, self.config.max_utterance_seconds)
        return buffer

    async def start_stream(self, *, frame_ms: int = 30) -> None:
        if self._process is not None and self._process.returncode is None:
            self.stream_active = True
            return
        binary = shutil.which("arecord")
        if binary is None:
            raise AudioError("arecord is not installed")
        sample_rate = self.config.sample_rate or CANONICAL_RATE
        self._frame_ms = frame_ms
        args = [
            binary,
            "-D",
            self.config.capture_device,
            "-f",
            "S16_LE",
            "-r",
            str(sample_rate),
            "-c",
            str(self.config.channels),
            "-t",
            "raw",
        ]
        try:
            self._process = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise AudioError(f"failed to start capture stream: {exc}") from exc
        self.stream_active = True

    async def read_frame(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        if cancel is not None:
            cancel.raise_if_cancelled()
        if not self.stream_active or self._process is None:
            await self.start_stream(frame_ms=frame_ms)
        process = self._process
        if process is None or process.stdout is None:
            raise AudioError("capture stream has no stdout")
        sample_rate = self.config.sample_rate or CANONICAL_RATE
        frame_bytes = max(2, int(sample_rate * frame_ms / 1000.0) * self.config.channels * 2)
        try:
            chunk = await asyncio.wait_for(
                process.stdout.readexactly(frame_bytes),
                timeout=2.0,
            )
        except TimeoutError as exc:
            raise AudioError("capture stream timed out") from exc
        except asyncio.IncompleteReadError as exc:
            detail = "capture stream ended"
            if process.stderr is not None:
                err = await process.stderr.read()
                if err:
                    detail = err.decode("utf-8", errors="replace").strip() or detail
            raise AudioError(detail) from exc
        return AudioBuffer(
            pcm=chunk,
            sample_rate=sample_rate,
            channels=self.config.channels,
        )

    async def frames(
        self,
        *,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[AudioBuffer]:
        started_here = not self.stream_active
        await self.start_stream(frame_ms=frame_ms)
        try:
            while True:
                yield await self.read_frame(frame_ms=frame_ms, cancel=cancel)
        finally:
            if started_here:
                await self.close()

    async def record_utterance(
        self,
        *,
        max_seconds: float,
        vad: VadLike,
        capture_timeout_seconds: float,
        frame_ms: int = 30,
        cancel: CancelToken | None = None,
        preroll: AudioBuffer | None = None,
        keep_stream: bool = False,
    ) -> AudioBuffer:
        vad.reset()
        collected: list[AudioBuffer] = []
        speech_started = False
        elapsed = 0.0
        if preroll is not None and preroll.pcm:
            collected.append(preroll)
            elapsed += preroll.duration_seconds
            decision = vad.process(preroll)
            if decision.speech:
                speech_started = True
        started_here = not self.stream_active
        await self.start_stream(frame_ms=frame_ms)
        try:
            while True:
                frame = await self.read_frame(frame_ms=frame_ms, cancel=cancel)
                collected.append(frame)
                elapsed += frame.duration_seconds
                decision = vad.process(frame)
                if decision.speech:
                    speech_started = True
                if decision.ended:
                    break
                if elapsed >= max_seconds:
                    break
                if not speech_started and elapsed >= capture_timeout_seconds:
                    break
        finally:
            if started_here and not keep_stream:
                await self.close()
        if not collected:
            raise AudioError("empty capture")
        buffer = concat_buffers(collected)
        enforce_duration(buffer, max_seconds + 0.1)
        enforce_size(buffer.pcm, self.config.max_upload_bytes)
        return buffer

    async def close(self) -> None:
        if self._process is not None and self._process.returncode is None:
            self._process.kill()
            await self._process.wait()
        self._process = None
        self.stream_active = False


async def _communicate_with_cancel(
    process: asyncio.subprocess.Process,
    *,
    limit_seconds: float,
    cancel: CancelToken | None,
) -> tuple[bytes, bytes]:
    communicate = asyncio.create_task(process.communicate())
    waiter: asyncio.Task[None] | None = None
    try:
        if cancel is None:
            stdout, stderr = await asyncio.wait_for(communicate, timeout=limit_seconds)
            return stdout, stderr
        waiter = asyncio.create_task(cancel.wait())
        done, _pending = await asyncio.wait(
            {communicate, waiter},
            timeout=limit_seconds,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if waiter in done:
            process.kill()
            await process.wait()
            communicate.cancel()
            raise CancellationError("capture cancelled")
        if communicate in done:
            return communicate.result()
        process.kill()
        await process.wait()
        raise AudioError("capture timed out")
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise AudioError("capture timed out") from exc
    finally:
        if waiter is not None:
            waiter.cancel()


def build_capture(config: AudioConfig, *, wav_path: Path | None = None) -> CaptureAdapter:
    if wav_path is not None:
        return FileCapture(wav_path, max_bytes=config.max_upload_bytes)
    if config.backend == "mock":
        return MockCapture()
    if config.backend == "alsa":
        return AlsaCapture(config)
    if config.backend == "sounddevice":
        return SoundDeviceCapture(config)
    raise AudioError(f"unsupported audio backend: {config.backend}")


class SoundDeviceCapture(CaptureAdapter):
    def __init__(self, config: AudioConfig) -> None:
        super().__init__()
        self.config = config

    async def record(
        self,
        *,
        max_seconds: float,
        cancel: CancelToken | None = None,
    ) -> AudioBuffer:
        try:
            import importlib

            sd = importlib.import_module("sounddevice")
        except Exception as exc:
            raise AudioError("sounddevice is not installed") from exc
        if cancel is not None:
            cancel.raise_if_cancelled()
        frames = int(max_seconds * self.config.sample_rate)
        try:
            recording = await asyncio.to_thread(
                sd.rec,
                frames,
                samplerate=self.config.sample_rate,
                channels=self.config.channels,
                dtype="int16",
                device=self.config.capture_device,
            )
            await asyncio.to_thread(sd.wait)
        except Exception as exc:
            raise AudioError(f"sounddevice capture failed: {exc}") from exc
        pcm = recording.tobytes()
        return AudioBuffer(
            pcm=pcm,
            sample_rate=self.config.sample_rate,
            channels=self.config.channels,
        )


# Imported by tests that need a silent fixture helper.
def silent_capture(duration: float = 0.4) -> MockCapture:
    return MockCapture(silence(duration))
