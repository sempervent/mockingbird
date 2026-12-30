"""Speech recognition provider protocol."""

from __future__ import annotations

from typing import Protocol

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.cancel import CancelToken
from mockingbird.providers.types import ProviderHealth, TranscriptionResult


class SpeechToText(Protocol):
    name: str
    model: str

    async def transcribe(
        self,
        audio: AudioBuffer,
        *,
        language: str | None = None,
        cancel: CancelToken | None = None,
    ) -> TranscriptionResult: ...

    async def health(self) -> ProviderHealth: ...

    async def aclose(self) -> None: ...
