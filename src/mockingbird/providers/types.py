"""Normalized provider result types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ProviderHealth:
    name: str
    available: bool
    detail: str
    latency_ms: float | None = None


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    text: str
    start: float | None = None
    end: float | None = None
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    text: str
    language: str | None
    duration: float
    provider: str
    model: str
    latency_ms: float
    segments: tuple[TranscriptSegment, ...] = ()
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class ChatResult:
    text: str
    provider: str
    model: str
    latency_ms: float
    first_token_ms: float | None = None
    finish_reason: str | None = None


@dataclass(frozen=True, slots=True)
class SpeechResult:
    pcm_wav: bytes
    provider: str
    model: str
    latency_ms: float
    sample_rate: int
    duration: float


@dataclass(frozen=True, slots=True)
class VadDecision:
    speech: bool
    ended: bool
    rms: float


@dataclass(frozen=True, slots=True)
class WakeEvent:
    detected: bool
    phrase: str | None = None
    confidence: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
