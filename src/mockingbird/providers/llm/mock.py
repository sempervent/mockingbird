"""Deterministic mock language model."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Sequence

from mockingbird.cancel import CancelToken
from mockingbird.errors import ProviderError
from mockingbird.providers.llm.sanitize import sanitize_spoken_text
from mockingbird.providers.types import ChatMessage, ChatResult, ProviderHealth


class MockLanguageModel:
    name = "mock"
    model = "mock-llm"

    def __init__(self, reply: str = "Gamehendge is reachable. I am Mockingbird.") -> None:
        self.reply = reply
        self.fail = False
        self.calls: list[list[ChatMessage]] = []

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        cancel: CancelToken | None = None,
    ) -> ChatResult:
        started = time.perf_counter()
        if cancel is not None:
            cancel.raise_if_cancelled()
        if self.fail:
            raise ProviderError("mock LLM failure", provider=self.name, retryable=True)
        self.calls.append(list(messages))
        text = sanitize_spoken_text(self.reply)
        latency = (time.perf_counter() - started) * 1000
        return ChatResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            first_token_ms=latency,
            finish_reason="stop",
        )

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[str]:
        result = await self.complete(messages, cancel=cancel)
        for token in result.text.split():
            if cancel is not None:
                cancel.raise_if_cancelled()
            yield token + " "

    async def list_models(self) -> list[str]:
        return [self.model]

    async def health(self) -> ProviderHealth:
        return ProviderHealth(self.name, not self.fail, "mock language model ready")

    async def aclose(self) -> None:
        return None
