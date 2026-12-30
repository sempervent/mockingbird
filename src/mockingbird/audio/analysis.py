"""Signal checks for clipping, silence, and duration."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.errors import AudioFormatError


@dataclass(frozen=True, slots=True)
class AudioStats:
    duration_seconds: float
    rms: float
    peak: int
    clipping: bool
    silent: bool
    frame_count: int


def analyze(
    buffer: AudioBuffer,
    *,
    silence_rms_threshold: float,
    clipping_peak_threshold: int,
) -> AudioStats:
    if buffer.frame_count == 0:
        return AudioStats(0.0, 0.0, 0, False, True, 0)
    samples = buffer.samples().astype(np.int32)
    peak = int(np.max(np.abs(samples))) if samples.size else 0
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2))) if samples.size else 0.0
    return AudioStats(
        duration_seconds=buffer.duration_seconds,
        rms=rms,
        peak=peak,
        clipping=peak >= clipping_peak_threshold,
        silent=rms < silence_rms_threshold,
        frame_count=buffer.frame_count,
    )


def enforce_duration(buffer: AudioBuffer, max_seconds: float) -> None:
    if buffer.duration_seconds > max_seconds + 0.05:
        raise AudioFormatError(
            f"audio duration {buffer.duration_seconds:.2f}s exceeds maximum {max_seconds:.2f}s"
        )


def enforce_size(payload: bytes, max_bytes: int) -> None:
    if len(payload) > max_bytes:
        raise AudioFormatError(f"audio payload {len(payload)} bytes exceeds maximum {max_bytes}")
