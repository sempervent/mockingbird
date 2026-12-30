"""Language inference provider protocol."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from mockingbird.cancel import CancelToken
from mockingbird.providers.types import ChatMessage, ChatResult, ProviderHealth


class LanguageModel(Protocol):
    name: str
    model: str

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        cancel: CancelToken | None = None,
    ) -> ChatResult: ...

    def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        cancel: CancelToken | None = None,
    ) -> AsyncIterator[str]: ...

    async def list_models(self) -> list[str]: ...

    async def health(self) -> ProviderHealth: ...

    async def aclose(self) -> None: ...
