"""Audio playback adapters with exclusive speech ownership."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.audio.wav import write_wav
from mockingbird.cancel import CancelToken
from mockingbird.config import AudioConfig
from mockingbird.errors import AudioError, CancellationError


class PlaybackAdapter:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.playing = False

    async def play(self, buffer: AudioBuffer, *, cancel: CancelToken | None = None) -> None:
        raise NotImplementedError

    async def stop(self) -> None:
        return None


class MockPlayback(PlaybackAdapter):
    def __init__(self) -> None:
        super().__init__()
        self.played: list[AudioBuffer] = []
        self.fail_next = False

    async def play(self, buffer: AudioBuffer, *, cancel: CancelToken | None = None) -> None:
        async with self._lock:
            if self.fail_next:
                self.fail_next = False
                raise AudioError("mock playback device disconnected")
            self.playing = True
            try:
                if cancel is not None and cancel.cancelled:
                    raise CancellationError("playback cancelled")
                self.played.append(buffer)
                await asyncio.sleep(min(0.01, max(buffer.duration_seconds, 0.0)))
            finally:
                self.playing = False

    async def stop(self) -> None:
        self.playing = False


class AlsaPlayback(PlaybackAdapter):
    def __init__(self, config: AudioConfig) -> None:
        super().__init__()
        self.config = config
        self._process: asyncio.subprocess.Process | None = None

    async def play(self, buffer: AudioBuffer, *, cancel: CancelToken | None = None) -> None:
        binary = shutil.which("aplay")
        if binary is None:
            raise AudioError("aplay is not installed")
        async with self._lock:
            self.playing = True
            tmp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
                    tmp_path = Path(handle.name)
                write_wav(tmp_path, buffer)
                args = [binary, "-D", self.config.playback_device, "-q", str(tmp_path)]
                self._process = await asyncio.create_subprocess_exec(
                    *args,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )
                communicate = asyncio.create_task(self._process.communicate())
                timeout = max(2.0, buffer.duration_seconds + 3.0)
                if cancel is None:
                    _stdout, stderr = await asyncio.wait_for(communicate, timeout=timeout)
                else:
                    waiter = asyncio.create_task(cancel.wait())
                    done, _pending = await asyncio.wait(
                        {communicate, waiter},
                        timeout=timeout,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    waiter.cancel()
                    if waiter in done:
                        await self.stop()
                        raise CancellationError("playback cancelled")
                    if communicate not in done:
                        await self.stop()
                        raise AudioError("playback timed out")
                    _stdout, stderr = communicate.result()
                if self._process.returncode not in {0, None}:
                    detail = stderr.decode("utf-8", errors="replace").strip() or "aplay failed"
                    raise AudioError(f"playback failed: {detail}")
            except FileNotFoundError as exc:
                raise AudioError("playback device is unavailable") from exc
            finally:
                self.playing = False
                self._process = None
                if tmp_path is not None:
                    tmp_path.unlink(missing_ok=True)

    async def stop(self) -> None:
        if self._process is not None and self._process.returncode is None:
            self._process.kill()
            await self._process.wait()
        self.playing = False
        self._process = None


def build_playback(config: AudioConfig) -> PlaybackAdapter:
    if config.backend == "mock":
        return MockPlayback()
    if config.backend in {"alsa", "sounddevice"}:
        return AlsaPlayback(config)
    raise AudioError(f"unsupported audio backend: {config.backend}")
