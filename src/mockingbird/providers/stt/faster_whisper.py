"""Optional CPU reference transcription provider."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError, ProviderUnavailableError
from mockingbird.providers.types import ProviderHealth, TranscriptionResult, TranscriptSegment


class FasterWhisperSpeechToText:
    name = "faster-whisper"

    def __init__(self, model: str = "base", language: str = "en") -> None:
        self.model = model
        self.language = language
        self._engine: Any = None

    def _load(self) -> Any:
        if self._engine is not None:
            return self._engine
        try:
            import importlib

            module = importlib.import_module("faster_whisper")
            whisper_model = module.WhisperModel
        except Exception as exc:
            raise ProviderUnavailableError(
                "faster-whisper is not installed; install the cpu-stt extra",
                provider=self.name,
            ) from exc
        self._engine = whisper_model(self.model, device="cpu", compute_type="int8")
        return self._engine

    async def transcribe(
        self,
        audio: AudioBuffer,
        *,
        language: str | None = None,
        cancel: CancelToken | None = None,
    ) -> TranscriptionResult:
        import asyncio

        started = time.perf_counter()
        if cancel is not None:
            cancel.raise_if_cancelled()
        engine = self._load()
        samples = audio.samples().astype(np.float32) / 32768.0

        def _run() -> tuple[str, list[TranscriptSegment], str | None]:
            segments_iter, info = engine.transcribe(
                samples,
                language=language or self.language,
                beam_size=1,
            )
            segments: list[TranscriptSegment] = []
            texts: list[str] = []
            for segment in segments_iter:
                text = str(segment.text).strip()
                if not text:
                    continue
                texts.append(text)
                segments.append(
                    TranscriptSegment(
                        text=text,
                        start=float(segment.start),
                        end=float(segment.end),
                    )
                )
            detected = getattr(info, "language", None)
            return " ".join(texts).strip(), segments, detected

        text, segments, detected = await asyncio.to_thread(_run)
        if cancel is not None:
            cancel.raise_if_cancelled()
        if not text:
            raise ProviderError("empty transcript", provider=self.name)
        latency = (time.perf_counter() - started) * 1000
        return TranscriptionResult(
            text=text,
            language=detected or language or self.language,
            duration=audio.duration_seconds,
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            segments=tuple(segments),
        )

    async def health(self) -> ProviderHealth:
        try:
            self._load()
        except ProviderUnavailableError as exc:
            return ProviderHealth(self.name, False, str(exc))
        return ProviderHealth(self.name, True, "faster-whisper loaded")

    async def aclose(self) -> None:
        self._engine = None
