"""WAV validation and conversion to canonical PCM."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np

from mockingbird.audio.buffer import (
    CANONICAL_CHANNELS,
    CANONICAL_RATE,
    CANONICAL_WIDTH,
    AudioBuffer,
)
from mockingbird.errors import AudioFormatError


def write_wav(path: Path, buffer: AudioBuffer) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(buffer.channels)
        handle.setsampwidth(buffer.sample_width)
        handle.setframerate(buffer.sample_rate)
        handle.writeframes(buffer.pcm)


def wav_bytes(buffer: AudioBuffer) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as handle:
        handle.setnchannels(buffer.channels)
        handle.setsampwidth(buffer.sample_width)
        handle.setframerate(buffer.sample_rate)
        handle.writeframes(buffer.pcm)
    return output.getvalue()


def load_wav(path: Path, *, max_bytes: int | None = None) -> AudioBuffer:
    if path.suffix.lower() != ".wav":
        raise AudioFormatError(f"audio file must use a .wav suffix: {path}")
    if not path.is_file():
        raise AudioFormatError(f"audio file not found: {path}")
    payload = path.read_bytes()
    if max_bytes is not None and len(payload) > max_bytes:
        raise AudioFormatError(f"audio file exceeds maximum size of {max_bytes} bytes")
    return decode_wav_bytes(payload)


def decode_wav_bytes(payload: bytes) -> AudioBuffer:
    if len(payload) < 12 or payload[0:4] != b"RIFF" or payload[8:12] != b"WAVE":
        raise AudioFormatError("malformed WAV header")
    try:
        with wave.open(io.BytesIO(payload), "rb") as handle:
            channels = handle.getnchannels()
            sample_width = handle.getsampwidth()
            sample_rate = handle.getframerate()
            frames = handle.readframes(handle.getnframes())
    except wave.Error as exc:
        raise AudioFormatError(f"malformed WAV: {exc}") from exc
    if channels < 1 or sample_rate <= 0 or sample_width not in {1, 2, 4}:
        raise AudioFormatError("unsupported WAV format")
    buffer = AudioBuffer(
        pcm=frames,
        sample_rate=sample_rate,
        channels=channels,
        sample_width=sample_width,
    )
    return to_canonical(buffer)


def to_canonical(buffer: AudioBuffer) -> AudioBuffer:
    samples = _to_mono_int16(buffer)
    if buffer.sample_rate != CANONICAL_RATE:
        samples = _resample(samples, buffer.sample_rate, CANONICAL_RATE)
    pcm = samples.astype("<i2").tobytes()
    return AudioBuffer(
        pcm=pcm,
        sample_rate=CANONICAL_RATE,
        channels=CANONICAL_CHANNELS,
        sample_width=CANONICAL_WIDTH,
    )


def _to_mono_int16(buffer: AudioBuffer) -> np.ndarray:
    if buffer.sample_width == 1:
        data = np.frombuffer(buffer.pcm, dtype=np.uint8).astype(np.int16)
        data = (data - 128) << 8
    elif buffer.sample_width == 2:
        data = np.frombuffer(buffer.pcm, dtype="<i2").astype(np.int16)
    elif buffer.sample_width == 4:
        data = (np.frombuffer(buffer.pcm, dtype="<i4") >> 16).astype(np.int16)
    else:
        raise AudioFormatError(f"unsupported sample width {buffer.sample_width}")
    if buffer.channels > 1:
        usable = (data.size // buffer.channels) * buffer.channels
        data = data[:usable].reshape(-1, buffer.channels).mean(axis=1).astype(np.int16)
    return data


def _resample(samples: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if samples.size == 0 or source_rate == target_rate:
        return samples.astype(np.int16)
    duration = samples.size / float(source_rate)
    target_count = max(1, round(duration * target_rate))
    source_x = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
    target_x = np.linspace(0.0, 1.0, num=target_count, endpoint=False)
    resampled = np.interp(target_x, source_x, samples.astype(np.float64))
    return np.clip(resampled, -32768, 32767).astype(np.int16)


def silence(duration_seconds: float, sample_rate: int = CANONICAL_RATE) -> AudioBuffer:
    frames = max(0, int(duration_seconds * sample_rate))
    return AudioBuffer(pcm=b"\x00\x00" * frames, sample_rate=sample_rate)


def tone(
    duration_seconds: float,
    *,
    frequency: float = 440.0,
    amplitude: int = 8000,
    sample_rate: int = CANONICAL_RATE,
) -> AudioBuffer:
    frames = max(1, int(duration_seconds * sample_rate))
    t = np.arange(frames) / float(sample_rate)
    samples = (amplitude * np.sin(2 * np.pi * frequency * t)).astype("<i2")
    return AudioBuffer(pcm=samples.tobytes(), sample_rate=sample_rate)
