"""eSpeak NG reference speech synthesizer."""

from __future__ import annotations

import asyncio
import shutil
import time

from mockingbird.audio.wav import decode_wav_bytes
from mockingbird.cancel import CancelToken
from mockingbird.errors import CancellationError, ProviderError, ProviderUnavailableError
from mockingbird.providers.types import ProviderHealth, SpeechResult


class EspeakSpeechSynthesizer:
    name = "espeak"
    model = "espeak-ng"

    def __init__(self, *, binary: str = "espeak-ng", speed: int = 155, voice: str = "en") -> None:
        self.binary = binary
        self.speed = speed
        self.voice = voice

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
        binary = shutil.which(self.binary)
        if binary is None:
            raise ProviderUnavailableError(f"{self.binary} is not installed", provider=self.name)
        args = [
            binary,
            "-v",
            self.voice,
            "-s",
            str(self.speed),
            "--stdout",
            cleaned,
        ]
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        communicate = asyncio.create_task(process.communicate())
        waiter: asyncio.Task[None] | None = None
        try:
            if cancel is None:
                stdout, stderr = await communicate
            else:
                waiter = asyncio.create_task(cancel.wait())
                done, _pending = await asyncio.wait(
                    {communicate, waiter},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if waiter in done:
                    process.kill()
                    await process.wait()
                    raise CancellationError("speech synthesis cancelled")
                stdout, stderr = communicate.result()
        finally:
            if waiter is not None:
                waiter.cancel()
        if process.returncode not in {0, None} or not stdout:
            detail = stderr.decode("utf-8", errors="replace").strip() or "espeak-ng failed"
            raise ProviderError(detail, provider=self.name)
        buffer = decode_wav_bytes(stdout)
        latency = (time.perf_counter() - started) * 1000
        from mockingbird.audio.wav import wav_bytes

        return SpeechResult(
            pcm_wav=stdout if stdout[0:4] == b"RIFF" else wav_bytes(buffer),
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            sample_rate=buffer.sample_rate,
            duration=buffer.duration_seconds,
        )

    async def health(self) -> ProviderHealth:
        if shutil.which(self.binary) is None:
            return ProviderHealth(self.name, False, f"{self.binary} is not installed")
        return ProviderHealth(self.name, True, "espeak-ng available")

    async def aclose(self) -> None:
        return None
