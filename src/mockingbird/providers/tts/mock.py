"""Deterministic mock speech synthesizer."""

from __future__ import annotations

import time

from mockingbird.audio.wav import tone, wav_bytes
from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError
from mockingbird.providers.types import ProviderHealth, SpeechResult


class MockSpeechSynthesizer:
    name = "mock"
    model = "mock-tts"

    def __init__(self) -> None:
        self.fail = False
        self.spoken: list[str] = []

    async def synthesize(
        self,
        text: str,
        *,
        cancel: CancelToken | None = None,
    ) -> SpeechResult:
        started = time.perf_counter()
        if cancel is not None:
            cancel.raise_if_cancelled()
        if self.fail:
            raise ProviderError("mock TTS failure", provider=self.name, retryable=True)
        cleaned = text.strip()
        if not cleaned:
            raise ProviderError("cannot synthesize empty text", provider=self.name)
        self.spoken.append(cleaned)
        duration = min(1.2, 0.08 * max(1, len(cleaned.split())))
        buffer = tone(duration, frequency=330.0, amplitude=3000)
        latency = (time.perf_counter() - started) * 1000
        return SpeechResult(
            pcm_wav=wav_bytes(buffer),
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            sample_rate=buffer.sample_rate,
            duration=buffer.duration_seconds,
        )

    async def health(self) -> ProviderHealth:
        return ProviderHealth(self.name, not self.fail, "mock speech ready")

    async def aclose(self) -> None:
        return None
