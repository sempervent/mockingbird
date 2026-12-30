"""Canonical PCM audio buffers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

CANONICAL_RATE = 16000
CANONICAL_CHANNELS = 1
CANONICAL_WIDTH = 2


@dataclass(frozen=True, slots=True)
class AudioBuffer:
    pcm: bytes
    sample_rate: int = CANONICAL_RATE
    channels: int = CANONICAL_CHANNELS
    sample_width: int = CANONICAL_WIDTH

    @property
    def frame_count(self) -> int:
        frame_size = self.channels * self.sample_width
        if frame_size == 0:
            return 0
        return len(self.pcm) // frame_size

    @property
    def duration_seconds(self) -> float:
        if self.sample_rate <= 0:
            return 0.0
        return self.frame_count / float(self.sample_rate)

    def samples(self) -> np.ndarray:
        if self.sample_width != 2:
            raise ValueError("only 16-bit PCM is supported")
        data = np.frombuffer(self.pcm, dtype="<i2")
        if self.channels > 1:
            data = data.reshape(-1, self.channels).mean(axis=1).astype("<i2")
        return data

    def is_canonical(self) -> bool:
        return (
            self.sample_rate == CANONICAL_RATE
            and self.channels == CANONICAL_CHANNELS
            and self.sample_width == CANONICAL_WIDTH
        )


def concat_buffers(buffers: list[AudioBuffer]) -> AudioBuffer:
    if not buffers:
        return AudioBuffer(pcm=b"", sample_rate=CANONICAL_RATE)
    first = buffers[0]
    pcm = b"".join(item.pcm for item in buffers)
    return AudioBuffer(
        pcm=pcm,
        sample_rate=first.sample_rate,
        channels=first.channels,
        sample_width=first.sample_width,
    )
