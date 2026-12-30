"""Bounded in-memory PCM ring buffer for wake-word pre-roll."""

from __future__ import annotations

from collections import deque

from mockingbird.audio.buffer import CANONICAL_RATE, CANONICAL_WIDTH, AudioBuffer


class RingBuffer:
    """Keep a bounded window of recent PCM. Oldest audio is discarded first."""

    def __init__(self, max_seconds: float = 5.0, *, sample_rate: int = CANONICAL_RATE) -> None:
        if max_seconds <= 0:
            raise ValueError("max_seconds must be positive")
        if max_seconds > 5.0:
            raise ValueError("audio buffer must not exceed 5 seconds")
        self.max_seconds = max_seconds
        self.sample_rate = sample_rate
        self._max_bytes = int(max_seconds * sample_rate * CANONICAL_WIDTH)
        self._chunks: deque[bytes] = deque()
        self._size = 0

    @property
    def size_bytes(self) -> int:
        return self._size

    @property
    def duration_seconds(self) -> float:
        if self.sample_rate <= 0:
            return 0.0
        return (self._size / CANONICAL_WIDTH) / float(self.sample_rate)

    def push(self, pcm: bytes) -> None:
        if not pcm:
            return
        self._chunks.append(pcm)
        self._size += len(pcm)
        while self._size > self._max_bytes and self._chunks:
            overflow = self._size - self._max_bytes
            oldest = self._chunks[0]
            if len(oldest) <= overflow:
                self._chunks.popleft()
                self._size -= len(oldest)
            else:
                self._chunks[0] = oldest[overflow:]
                self._size -= overflow

    def snapshot(self) -> bytes:
        return b"".join(self._chunks)

    def tail(self, duration_ms: int) -> AudioBuffer:
        if duration_ms <= 0:
            return AudioBuffer(pcm=b"", sample_rate=self.sample_rate)
        want = int(self.sample_rate * duration_ms / 1000.0) * CANONICAL_WIDTH
        payload = self.snapshot()
        if want < len(payload):
            payload = payload[-want:]
        return AudioBuffer(pcm=payload, sample_rate=self.sample_rate)

    def as_buffer(self) -> AudioBuffer:
        return AudioBuffer(pcm=self.snapshot(), sample_rate=self.sample_rate)

    def clear(self) -> None:
        self._chunks.clear()
        self._size = 0


class FrameAssembler:
    """Rechunk arbitrary PCM into fixed detector frames."""

    def __init__(self, frame_bytes: int) -> None:
        if frame_bytes < 2:
            raise ValueError("frame_bytes must be at least 2")
        self.frame_bytes = frame_bytes
        self._pending = bytearray()

    def push(self, pcm: bytes) -> list[bytes]:
        if pcm:
            self._pending.extend(pcm)
        frames: list[bytes] = []
        while len(self._pending) >= self.frame_bytes:
            frames.append(bytes(self._pending[: self.frame_bytes]))
            del self._pending[: self.frame_bytes]
        return frames

    def clear(self) -> None:
        self._pending.clear()
