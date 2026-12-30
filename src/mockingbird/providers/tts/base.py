"""Speech synthesis provider protocol."""

from __future__ import annotations

from typing import Protocol

from mockingbird.cancel import CancelToken
from mockingbird.providers.types import ProviderHealth, SpeechResult


class SpeechSynthesizer(Protocol):
    name: str
    model: str

    async def synthesize(
        self,
        text: str,
        *,
        cancel: CancelToken | None = None,
    ) -> SpeechResult: ...

    async def health(self) -> ProviderHealth: ...

    async def aclose(self) -> None: ...
