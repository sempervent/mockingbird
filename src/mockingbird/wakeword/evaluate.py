"""Offline WAV evaluation using the actual wake-word provider."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.audio.wav import load_wav
from mockingbird.config import Settings
from mockingbird.providers.wakeword.base import WakeWordProvider, build_wakeword

# Local offline evaluation may inspect long recordings that exceed the upload cap.
OFFLINE_WAV_MAX_BYTES = 200 * 1024 * 1024


def append_trailing_silence(buffer: AudioBuffer, silence_ms: int) -> AudioBuffer:
    if silence_ms <= 0:
        return buffer
    pad = b"\x00\x00" * int(buffer.sample_rate * silence_ms / 1000.0) * buffer.channels
    return AudioBuffer(
        pcm=buffer.pcm + pad,
        sample_rate=buffer.sample_rate,
        channels=buffer.channels,
        sample_width=buffer.sample_width,
    )


def frames_from_buffer(buffer: AudioBuffer, frame_ms: int) -> list[AudioBuffer]:
    frame_bytes = max(2, int(buffer.sample_rate * frame_ms / 1000.0) * buffer.channels * 2)
    frames: list[AudioBuffer] = []
    offset = 0
    pcm = buffer.pcm
    while offset < len(pcm):
        chunk = pcm[offset : offset + frame_bytes]
        if len(chunk) < frame_bytes:
            chunk = chunk + (b"\x00" * (frame_bytes - len(chunk)))
        frames.append(
            AudioBuffer(
                pcm=chunk,
                sample_rate=buffer.sample_rate,
                channels=buffer.channels,
                sample_width=buffer.sample_width,
            )
        )
        offset += frame_bytes
    return frames


def evaluate_buffer(
    provider: WakeWordProvider,
    buffer: AudioBuffer,
    *,
    frame_ms: int,
    threshold: float,
    model_id: str,
    phrase_end_seconds: float | None = None,
) -> dict[str, Any]:
    reset = getattr(provider, "reset", None)
    if callable(reset):
        reset()
    detections: list[dict[str, Any]] = []
    scores: list[float] = []
    latencies: list[float] = []
    elapsed_audio = 0.0
    started = time.perf_counter()
    frames = frames_from_buffer(buffer, frame_ms)
    for frame in frames:
        t0 = time.perf_counter()
        event = provider.process(frame)
        infer = time.perf_counter() - t0
        latencies.append(infer)
        elapsed_audio += frame.duration_seconds
        score = event.confidence
        if score is None:
            score = 1.0 if event.detected or event.metadata.get("keyword") else 0.0
        scores.append(float(score))
        if event.detected:
            detections.append(
                {
                    "timestamp_seconds": elapsed_audio,
                    "phrase": event.phrase,
                    "confidence": event.confidence,
                    "score_kind": event.metadata.get("score_kind", "provider"),
                    "metadata": {
                        key: value for key, value in event.metadata.items() if key not in {"error"}
                    },
                }
            )
    wall = time.perf_counter() - started
    duration = buffer.duration_seconds
    detection_latency = None
    if detections:
        detect_at = float(detections[0]["timestamp_seconds"])
        end = phrase_end_seconds if phrase_end_seconds is not None else duration
        detection_latency = detect_at - end
    return {
        "model_id": model_id,
        "provider": provider.name,
        "audio_duration_seconds": duration,
        "frame_size_ms": frame_ms,
        "frame_count": len(frames),
        "threshold": threshold,
        "detections": detections,
        "detection_count": len(detections),
        "max_score": max(scores) if scores else 0.0,
        "score_distribution": {
            "min": min(scores) if scores else 0.0,
            "max": max(scores) if scores else 0.0,
            "mean": (sum(scores) / len(scores)) if scores else 0.0,
        },
        "inference_latency_seconds": {
            "mean": (sum(latencies) / len(latencies)) if latencies else 0.0,
            "max": max(latencies) if latencies else 0.0,
        },
        "processing_seconds": wall,
        "processing_speed_x": (duration / wall) if wall > 0 else 0.0,
        "real_time_factor": (wall / duration) if duration > 0 else 0.0,
        "detection_latency_seconds": detection_latency,
        "health": {
            "available": provider.health().available,
            "detail": provider.health().detail,
        },
    }


def evaluate_wav(
    settings: Settings,
    path: Path,
    *,
    provider: WakeWordProvider | None = None,
    phrase_end_seconds: float | None = None,
) -> dict[str, Any]:
    engine = provider or build_wakeword(settings.wakeword)
    buffer = load_wav(path, max_bytes=OFFLINE_WAV_MAX_BYTES)
    original_duration = buffer.duration_seconds
    padded = append_trailing_silence(buffer, settings.wakeword.eval_trailing_silence_ms)
    model_id = settings.wakeword.model_path or engine.name
    report = evaluate_buffer(
        engine,
        padded,
        frame_ms=settings.wakeword.detector_frame_ms,
        threshold=settings.wakeword.threshold,
        model_id=str(model_id),
        phrase_end_seconds=phrase_end_seconds,
    )
    report["file"] = str(path)
    report["audio_duration_seconds"] = original_duration
    report["eval_trailing_silence_ms"] = settings.wakeword.eval_trailing_silence_ms
    return report
