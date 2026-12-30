"""Remote OpenAI-compatible speech synthesis provider."""

from __future__ import annotations

import time

import httpx

from mockingbird.audio.wav import decode_wav_bytes
from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError, ProviderTimeoutError, ProviderUnavailableError
from mockingbird.providers.http import auth_headers
from mockingbird.providers.types import ProviderHealth, SpeechResult


class HttpSpeechSynthesizer:
    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        voice: str,
        timeout_seconds: float,
        api_key: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.voice = voice
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._owns_client = client is None

    async def synthesize(
        self,
        text: str,
        *,
        cancel: CancelToken | None = None,
    ) -> SpeechResult:
        started = time.perf_counter()
        if cancel is not None:
            cancel.raise_if_cancelled()
        cleaned = text.strip()
        if not cleaned:
            raise ProviderError("cannot synthesize empty text", provider=self.name)
        try:
            response = await self._client.post(
                f"{self.base_url}/audio/speech",
                json={"model": self.model, "voice": self.voice, "input": cleaned},
                headers=auth_headers(self.api_key),
                timeout=self.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("remote TTS timed out", provider=self.name) from exc
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"remote TTS is unreachable: {exc}", provider=self.name
            ) from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"remote TTS returned HTTP {response.status_code}",
                provider=self.name,
            )
        payload = response.content
        buffer = decode_wav_bytes(payload)
        latency = (time.perf_counter() - started) * 1000
        return SpeechResult(
            pcm_wav=payload,
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            sample_rate=buffer.sample_rate,
            duration=buffer.duration_seconds,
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
