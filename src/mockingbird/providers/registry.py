"""Provider selection and fallback."""

from __future__ import annotations

from dataclasses import dataclass

from mockingbird.config import Settings
from mockingbird.errors import ConfigurationError
from mockingbird.providers.llm.base import LanguageModel
from mockingbird.providers.llm.mock import MockLanguageModel
from mockingbird.providers.llm.ollama import OllamaLanguageModel
from mockingbird.providers.llm.openai_compat import OpenAICompatibleLanguageModel
from mockingbird.providers.stt.base import SpeechToText
from mockingbird.providers.stt.faster_whisper import FasterWhisperSpeechToText
from mockingbird.providers.stt.mock import MockSpeechToText
from mockingbird.providers.stt.openai_compat import (
    AuditusSpeechToText,
    OpenAICompatibleSpeechToText,
)
from mockingbird.providers.tts.base import SpeechSynthesizer
from mockingbird.providers.tts.espeak import EspeakSpeechSynthesizer
from mockingbird.providers.tts.http import HttpSpeechSynthesizer
from mockingbird.providers.tts.mock import MockSpeechSynthesizer
from mockingbird.providers.vad.energy import EnergyVad, MockVad, SileroVad, build_vad
from mockingbird.providers.wakeword.base import (
    DisabledWakeWord,
    EnergyWakeWord,
    MockWakeWord,
    OpenWakeWordProvider,
    build_wakeword,
)


@dataclass
class ProviderRegistry:
    stt: SpeechToText
    llm: LanguageModel
    tts: SpeechSynthesizer
    vad: EnergyVad | SileroVad | MockVad
    wakeword: DisabledWakeWord | MockWakeWord | EnergyWakeWord | OpenWakeWordProvider
    stt_fallback: SpeechToText | None = None
    llm_fallback: LanguageModel | None = None
    tts_fallback: SpeechSynthesizer | None = None

    async def aclose(self) -> None:
        for provider in (
            self.stt,
            self.llm,
            self.tts,
            self.stt_fallback,
            self.llm_fallback,
            self.tts_fallback,
        ):
            if provider is None:
                continue
            closer = getattr(provider, "aclose", None)
            if closer is not None:
                await closer()


def build_stt(settings: Settings, name: str | None = None) -> SpeechToText:
    provider = name or settings.stt.provider
    if provider == "mock":
        return MockSpeechToText(settings.stt.mock_text)
    if provider in {"openai-compatible", "openai"}:
        return OpenAICompatibleSpeechToText(
            name="openai-compatible",
            base_url=settings.stt.base_url,
            model=settings.stt.model,
            timeout_seconds=settings.stt.timeout_seconds,
            api_key=settings.stt.api_key,
            language=settings.stt.language,
        )
    if provider == "auditus":
        return AuditusSpeechToText(
            name="auditus",
            base_url=settings.stt.base_url,
            model=settings.stt.model,
            timeout_seconds=settings.stt.timeout_seconds,
            api_key=settings.stt.api_key,
            language=settings.stt.language,
        )
    if provider in {"faster-whisper", "cpu"}:
        return FasterWhisperSpeechToText(model=settings.stt.model, language=settings.stt.language)
    raise ConfigurationError(f"unknown STT provider: {provider}")


def build_llm(settings: Settings, name: str | None = None) -> LanguageModel:
    provider = name or settings.llm.provider
    if provider == "mock":
        return MockLanguageModel(settings.llm.mock_reply)
    if provider == "ollama":
        return OllamaLanguageModel(
            base_url=settings.llm.base_url,
            model=settings.llm.model,
            timeout_seconds=settings.llm.timeout_seconds,
            temperature=settings.llm.temperature,
            max_tokens=settings.llm.max_tokens,
        )
    if provider in {"openai-compatible", "openai"}:
        return OpenAICompatibleLanguageModel(
            base_url=settings.llm.base_url,
            model=settings.llm.model,
            timeout_seconds=settings.llm.timeout_seconds,
            temperature=settings.llm.temperature,
            max_tokens=settings.llm.max_tokens,
            api_key=settings.llm.api_key,
        )
    raise ConfigurationError(f"unknown LLM provider: {provider}")


def build_tts(settings: Settings, name: str | None = None) -> SpeechSynthesizer:
    provider = name or settings.tts.provider
    if provider == "mock":
        return MockSpeechSynthesizer()
    if provider in {"espeak", "espeak-ng"}:
        return EspeakSpeechSynthesizer(
            binary=settings.tts.espeak_binary,
            speed=settings.tts.speed,
            voice=settings.tts.voice,
        )
    if provider in {"openai-compatible", "http"}:
        return HttpSpeechSynthesizer(
            base_url=settings.tts.base_url,
            model=settings.tts.model,
            voice=settings.tts.voice,
            timeout_seconds=settings.tts.timeout_seconds,
            api_key=settings.tts.api_key,
        )
    raise ConfigurationError(f"unknown TTS provider: {provider}")


def build_registry(settings: Settings) -> ProviderRegistry:
    stt_fallback = (
        build_stt(settings, settings.stt.fallback_provider)
        if settings.stt.fallback_provider
        else None
    )
    llm_fallback = (
        build_llm(settings, settings.llm.fallback_provider)
        if settings.llm.fallback_provider
        else None
    )
    tts_fallback = (
        build_tts(settings, settings.tts.fallback_provider)
        if settings.tts.fallback_provider
        else None
    )
    return ProviderRegistry(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=build_tts(settings),
        vad=build_vad(settings.vad),
        wakeword=build_wakeword(settings.wakeword),
        stt_fallback=stt_fallback,
        llm_fallback=llm_fallback,
        tts_fallback=tts_fallback,
    )
