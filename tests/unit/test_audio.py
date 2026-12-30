from __future__ import annotations

from pathlib import Path

import pytest

from mockingbird.audio.analysis import analyze, enforce_duration, enforce_size
from mockingbird.audio.capture import FileCapture, MockCapture
from mockingbird.audio.playback import MockPlayback
from mockingbird.audio.wav import decode_wav_bytes, load_wav, silence, tone, wav_bytes, write_wav
from mockingbird.cancel import CancelToken
from mockingbird.errors import AudioFormatError, CancellationError


def test_canonical_roundtrip(tmp_path: Path) -> None:
    buffer = tone(0.2)
    path = tmp_path / "tone.wav"
    write_wav(path, buffer)
    loaded = load_wav(path)
    assert loaded.is_canonical()
    assert loaded.duration_seconds == pytest.approx(0.2, abs=0.02)


def test_malformed_wav() -> None:
    with pytest.raises(AudioFormatError):
        decode_wav_bytes(b"not a wav file")


def test_resample_and_stereo() -> None:
    import io
    import wave

    import numpy as np

    payload = io.BytesIO()
    samples = np.zeros((800, 2), dtype="<i2")
    samples[:, 0] = 1000
    with wave.open(payload, "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(samples.tobytes())
    buffer = decode_wav_bytes(payload.getvalue())
    assert buffer.sample_rate == 16000
    assert buffer.channels == 1


def test_duration_and_size_limits() -> None:
    buffer = tone(2.0)
    with pytest.raises(AudioFormatError):
        enforce_duration(buffer, 1.0)
    with pytest.raises(AudioFormatError):
        enforce_size(b"x" * 20, 10)


def test_silence_and_clipping() -> None:
    quiet = analyze(silence(0.2), silence_rms_threshold=250, clipping_peak_threshold=32700)
    assert quiet.silent
    loud = analyze(
        tone(0.2, amplitude=32767), silence_rms_threshold=250, clipping_peak_threshold=32000
    )
    assert loud.clipping


@pytest.mark.asyncio
async def test_file_capture(sample_wav: Path) -> None:
    capture = FileCapture(sample_wav, max_bytes=1_000_000)
    buffer = await capture.record(max_seconds=5)
    assert buffer.frame_count > 0


@pytest.mark.asyncio
async def test_mock_playback_exclusive() -> None:
    playback = MockPlayback()
    await playback.play(tone(0.05))
    assert len(playback.played) == 1


@pytest.mark.asyncio
async def test_capture_cancellation() -> None:
    token = CancelToken()
    token.cancel()
    with pytest.raises(CancellationError):
        await MockCapture().record(max_seconds=1, cancel=token)


def test_wav_bytes_header() -> None:
    payload = wav_bytes(tone(0.1))
    assert payload[:4] == b"RIFF"
