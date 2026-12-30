"""Deterministic mock transcription provider."""

from __future__ import annotations

import time

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError
from mockingbird.providers.types import ProviderHealth, TranscriptionResult


class MockSpeechToText:
    name = "mock"
    model = "mock-stt"

    def __init__(self, text: str = "How is Gamehendge doing?", *, fail: bool = False) -> None:
        self.text = text
        self.fail = fail
        self.empty = False

    async def transcribe(
        self,
        audio: AudioBuffer,
        *,
        language: str | None = None,
        cancel: CancelToken | None = None,
    ) -> TranscriptionResult:
        started = time.perf_counter()
        if cancel is not None:
            cancel.raise_if_cancelled()
        if self.fail:
            raise ProviderError("mock STT failure", provider=self.name, retryable=True)
        text = "" if self.empty else self.text
        if not text.strip():
            raise ProviderError("empty transcript", provider=self.name)
        latency = (time.perf_counter() - started) * 1000
        return TranscriptionResult(
            text=text,
            language=language or "en",
            duration=audio.duration_seconds,
            provider=self.name,
            model=self.model,
            latency_ms=latency,
        )

    async def health(self) -> ProviderHealth:
        return ProviderHealth(self.name, not self.fail, "mock transcription ready")

    async def aclose(self) -> None:
        return None
