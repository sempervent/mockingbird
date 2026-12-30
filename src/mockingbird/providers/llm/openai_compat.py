"""OpenAI-compatible chat completions provider."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Sequence

import httpx

from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError, ProviderTimeoutError, ProviderUnavailableError
from mockingbird.providers.http import auth_headers, request_json
from mockingbird.providers.llm.sanitize import sanitize_spoken_text
from mockingbird.providers.types import ChatMessage, ChatResult, ProviderHealth


class OpenAICompatibleLanguageModel:
    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float,
        temperature: float,
        max_tokens: int,
        api_key: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.api_key = api_key
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._owns_client = client is None

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        cancel: CancelToken | None = None,
    ) -> ChatResult:
        started = time.perf_counter()
        first_token_ms: float | None = None
        chunks: list[str] = []
        async for token in self.stream(messages, cancel=cancel):
            if first_token_ms is None:
                first_token_ms = (time.perf_counter() - started) * 1000
            chunks.append(token)
        text = sanitize_spoken_text("".join(chunks))
        if not text:
            raise ProviderError("language model returned empty speech", provider=self.name)
        latency = (time.perf_counter() - started) * 1000
        return ChatResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            first_token_ms=first_token_ms,
            finish_reason="stop",
        )

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[str]:
        if cancel is not None:
            cancel.raise_if_cancelled()
        payload = {
            "model": self.model,
            "messages": [{"role": item.role, "content": item.content} for item in messages],
            "stream": True,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        try:
            async with self._client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=auth_headers(self.api_key),
                timeout=self.timeout_seconds,
            ) as response:
                if response.status_code >= 400:
                    raise ProviderError(
                        f"openai-compatible LLM returned HTTP {response.status_code}",
                        provider=self.name,
                    )
                async for line in response.aiter_lines():
                    if cancel is not None:
                        cancel.raise_if_cancelled()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError as exc:
                        raise ProviderError(
                            "openai-compatible LLM returned malformed JSON",
                            provider=self.name,
                        ) from exc
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        yield str(content)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "openai-compatible LLM timed out", provider=self.name
            ) from exc
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"openai-compatible LLM is unreachable: {exc}",
                provider=self.name,
            ) from exc

    async def list_models(self) -> list[str]:
        body = await request_json(
            self._client,
            "GET",
            f"{self.base_url}/models",
            provider=self.name,
            timeout_seconds=min(10.0, self.timeout_seconds),
            headers=auth_headers(self.api_key),
        )
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list):
            return []
        names: list[str] = []
        for item in data:
            if isinstance(item, dict) and item.get("id"):
                names.append(str(item["id"]))
        return names

    async def health(self) -> ProviderHealth:
        started = time.perf_counter()
        try:
            names = await self.list_models()
            available = True
            detail = f"{len(names)} models"
        except Exception as exc:
            available = False
            detail = str(exc)
        latency = (time.perf_counter() - started) * 1000
        return ProviderHealth(self.name, available, detail, latency)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
