"""OpenAI-compatible and AUDITUS transcription adapters."""

from __future__ import annotations

import time

import httpx

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.audio.wav import wav_bytes
from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError
from mockingbird.providers.http import auth_headers, request_json
from mockingbird.providers.types import ProviderHealth, TranscriptionResult, TranscriptSegment


class OpenAICompatibleSpeechToText:
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        model: str,
        timeout_seconds: float,
        api_key: str | None = None,
        language: str = "en",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key
        self.language = language
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._owns_client = client is None

    async def transcribe(
        self,
        audio: AudioBuffer,
        *,
        language: str | None = None,
        cancel: CancelToken | None = None,
    ) -> TranscriptionResult:
        started = time.perf_counter()
        payload = wav_bytes(audio)
        files = {"file": ("utterance.wav", payload, "audio/wav")}
        data = {"model": self.model, "language": language or self.language}
        url = f"{self.base_url}/audio/transcriptions"
        body = await request_json(
            self._client,
            "POST",
            url,
            provider=self.name,
            timeout_seconds=self.timeout_seconds,
            cancel=cancel,
            files=files,
            data=data,
            headers=auth_headers(self.api_key),
        )
        if not isinstance(body, dict):
            raise ProviderError("transcription response was not an object", provider=self.name)
        text = str(body.get("text") or "").strip()
        if not text:
            raise ProviderError("empty transcript", provider=self.name)
        segments = _parse_segments(body.get("segments"))
        confidence = body.get("confidence")
        latency = (time.perf_counter() - started) * 1000
        return TranscriptionResult(
            text=text,
            language=body.get("language") or language or self.language,
            duration=audio.duration_seconds,
            provider=self.name,
            model=str(body.get("model") or self.model),
            latency_ms=latency,
            segments=segments,
            confidence=float(confidence) if isinstance(confidence, int | float) else None,
        )

    async def health(self) -> ProviderHealth:
        started = time.perf_counter()
        try:
            response = await self._client.get(
                f"{self.base_url}/models",
                headers=auth_headers(self.api_key),
                timeout=min(5.0, self.timeout_seconds),
            )
            available = response.status_code < 500
            detail = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            available = False
            detail = str(exc)
        latency = (time.perf_counter() - started) * 1000
        return ProviderHealth(self.name, available, detail, latency)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class AuditusSpeechToText(OpenAICompatibleSpeechToText):
    """AUDITUS is specified as an OpenAI-compatible transcription service."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float,
        api_key: str | None = None,
        language: str = "en",
        client: httpx.AsyncClient | None = None,
        name: str = "auditus",
    ) -> None:
        super().__init__(
            name=name,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            api_key=api_key,
            language=language,
            client=client,
        )


def _parse_segments(raw: object) -> tuple[TranscriptSegment, ...]:
    if not isinstance(raw, list):
        return ()
    segments: list[TranscriptSegment] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        confidence = item.get("confidence")
        segments.append(
            TranscriptSegment(
                text=text,
                start=_maybe_float(item.get("start")),
                end=_maybe_float(item.get("end")),
                confidence=float(confidence) if isinstance(confidence, int | float) else None,
            )
        )
    return tuple(segments)


def _maybe_float(value: object) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    return None
