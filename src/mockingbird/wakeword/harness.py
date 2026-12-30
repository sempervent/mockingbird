"""Event-level wake-word evaluation harness."""

from __future__ import annotations

import math
import os
import resource
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from mockingbird.audio.wav import load_wav
from mockingbird.config import Settings
from mockingbird.providers.wakeword.base import build_wakeword
from mockingbird.wakeword.evaluate import (
    OFFLINE_WAV_MAX_BYTES,
    append_trailing_silence,
    evaluate_buffer,
)
from mockingbird.wakeword.manifest import assert_split_integrity, load_manifest


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def _rss_mib() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux reports kilobytes.
    return usage / 1024.0


def _cpu_times() -> tuple[float, float]:
    times = os.times()
    return times.user + times.system, time.perf_counter()


def evaluate_manifest(
    settings: Settings,
    manifest_path: Path,
    *,
    split: str | None = None,
    threshold: float | None = None,
    keywords_score: float | None = None,
) -> dict[str, Any]:
    items = load_manifest(manifest_path)
    assert_split_integrity(items)
    if split is not None:
        items = [item for item in items if item.get("split") == split]
    config = settings.wakeword.model_copy()
    if threshold is not None:
        config.threshold = threshold
    if keywords_score is not None:
        config.keywords_score = keywords_score
    provider = build_wakeword(config)
    tp = fp = tn = fn = 0
    embedded_hits = 0
    embedded_total = 0
    false_events = 0
    negative_seconds = 0.0
    positive_seconds = 0.0
    latencies: list[float] = []
    score_values: list[float] = []
    reports: list[dict[str, Any]] = []
    cpu0, wall0 = _cpu_times()
    rss_before = _rss_mib()
    root = manifest_path.parent
    for item in items:
        wav_path = Path(str(item["path"]))
        if not wav_path.is_file():
            wav_path = root / wav_path
        buffer = load_wav(wav_path, max_bytes=OFFLINE_WAV_MAX_BYTES)
        original_duration = buffer.duration_seconds
        padded = append_trailing_silence(buffer, config.eval_trailing_silence_ms)
        phrase_end = item.get("phrase_end_seconds")
        report = evaluate_buffer(
            provider,
            padded,
            frame_ms=config.detector_frame_ms,
            threshold=config.threshold,
            model_id=str(config.model_path or provider.name),
            phrase_end_seconds=float(phrase_end) if phrase_end is not None else None,
        )
        report["audio_duration_seconds"] = original_duration
        report["eval_trailing_silence_ms"] = config.eval_trailing_silence_ms
        label = str(item.get("label", "negative"))
        detected = report["detection_count"] > 0
        report["label"] = label
        report["source_id"] = item.get("source_id")
        report["split"] = item.get("split")
        report["synthetic"] = bool(item.get("synthetic", True))
        reports.append(report)
        score_values.append(float(report["max_score"]))
        if label == "positive":
            positive_seconds += buffer.duration_seconds
            if detected:
                tp += 1
                latency = report["detection_latency_seconds"]
                if latency is not None:
                    latencies.append(float(latency))
            else:
                fn += 1
        elif label == "embedded_positive":
            embedded_total += 1
            if detected:
                embedded_hits += 1
        else:
            negative_seconds += buffer.duration_seconds
            events = _event_count(report["detections"], config.cooldown_seconds)
            false_events += events
            if events:
                fp += 1
            else:
                tn += 1
    cpu1, wall1 = _cpu_times()
    wall = max(1e-9, wall1 - wall0)
    cpu_seconds = max(0.0, cpu1 - cpu0)
    cores = os.cpu_count() or 1
    positives = tp + fn
    predicted_pos = tp + fp
    recall = (tp / positives) if positives else 0.0
    precision = (tp / predicted_pos) if predicted_pos else 0.0
    hours = negative_seconds / 3600.0
    fa_per_hour = (false_events / hours) if hours > 0 else None
    return {
        "provider": provider.name,
        "threshold": config.threshold,
        "keywords_score": config.keywords_score,
        "split": split,
        "counts": {
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
        },
        "recall": recall,
        "precision": precision,
        "false_rejection_rate": (fn / positives) if positives else 0.0,
        "embedded_positive": {
            "hits": embedded_hits,
            "total": embedded_total,
            "recall": (embedded_hits / embedded_total) if embedded_total else None,
        },
        "false_activations": false_events,
        "false_activations_per_hour": fa_per_hour,
        "negative_audio_seconds": negative_seconds,
        "positive_audio_seconds": positive_seconds,
        "latency_seconds": {
            "median": _percentile(latencies, 0.5),
            "p95": _percentile(latencies, 0.95),
            "samples": latencies,
        },
        "score_distribution": {
            "min": min(score_values) if score_values else 0.0,
            "max": max(score_values) if score_values else 0.0,
            "mean": (sum(score_values) / len(score_values)) if score_values else 0.0,
        },
        "cpu": {
            "cpu_seconds": cpu_seconds,
            "wall_seconds": wall,
            "percent_of_one_core": (cpu_seconds / wall) * 100.0,
            "percent_of_host": (cpu_seconds / wall) * 100.0 / cores,
            "host_cores": cores,
        },
        "rss_mib": {"before": rss_before, "after": _rss_mib()},
        "items": reports,
        "health": provider.health().detail,
        "synthetic_evaluation": all(bool(item.get("synthetic", True)) for item in items),
    }


def _event_count(detections: Iterable[dict[str, Any]], cooldown_seconds: float) -> int:
    count = 0
    last = -1e9
    for detection in detections:
        stamp = float(detection["timestamp_seconds"])
        if stamp - last >= cooldown_seconds:
            count += 1
            last = stamp
    return count


def threshold_sweep(
    settings: Settings,
    manifest_path: Path,
    *,
    split: str = "validation",
    thresholds: list[float] | None = None,
    scores: list[float] | None = None,
) -> dict[str, Any]:
    thresholds = thresholds or [0.05, 0.1, 0.15, 0.25, 0.35, 0.5]
    scores = scores or [1.0, 1.5, 2.0, 3.0, 4.0]
    rows: list[dict[str, Any]] = []
    for threshold in thresholds:
        for score in scores:
            result = evaluate_manifest(
                settings,
                manifest_path,
                split=split,
                threshold=threshold,
                keywords_score=score,
            )
            rows.append(
                {
                    "threshold": threshold,
                    "keywords_score": score,
                    "recall": result["recall"],
                    "precision": result["precision"],
                    "false_activations_per_hour": result["false_activations_per_hour"],
                    "false_rejection_rate": result["false_rejection_rate"],
                    "counts": result["counts"],
                }
            )
    selected = select_threshold(rows)
    return {"split": split, "rows": rows, "selected": selected}


def select_threshold(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    eligible = [
        row
        for row in rows
        if row["recall"] >= 0.95
        and (row["false_activations_per_hour"] is None or row["false_activations_per_hour"] <= 0.1)
    ]
    pool = eligible or rows
    if not pool:
        return None
    return sorted(
        pool,
        key=lambda row: (
            -float(row["recall"]),
            float(row["false_activations_per_hour"] or 0.0),
            -float(row["precision"]),
            -float(row["threshold"]),
        ),
    )[0]
