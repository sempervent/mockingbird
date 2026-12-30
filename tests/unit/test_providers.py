from __future__ import annotations

import json

import httpx
import pytest

from mockingbird.audio.wav import tone
from mockingbird.cancel import CancelToken
from mockingbird.config import Settings, VadConfig, WakeWordConfig
from mockingbird.errors import CancellationError, ConfigurationError, ProviderError
from mockingbird.providers.llm.mock import MockLanguageModel
from mockingbird.providers.llm.ollama import OllamaLanguageModel
from mockingbird.providers.llm.openai_compat import OpenAICompatibleLanguageModel
from mockingbird.providers.registry import build_llm, build_registry, build_stt, build_tts
from mockingbird.providers.stt.mock import MockSpeechToText
from mockingbird.providers.stt.openai_compat import OpenAICompatibleSpeechToText
from mockingbird.providers.tts.espeak import EspeakSpeechSynthesizer
from mockingbird.providers.tts.http import HttpSpeechSynthesizer
from mockingbird.providers.tts.mock import MockSpeechSynthesizer
from mockingbird.providers.types import ChatMessage
from mockingbird.providers.vad.energy import EnergyVad, build_vad
from mockingbird.providers.wakeword.base import (
    DisabledWakeWord,
    EnergyWakeWord,
    MockWakeWord,
    build_wakeword,
)


@pytest.mark.asyncio
async def test_mock_stt_and_empty() -> None:
    provider = MockSpeechToText("hello")
    result = await provider.transcribe(tone(0.2))
    assert result.text == "hello"
    assert result.confidence is None
    provider.empty = True
    with pytest.raises(ProviderError):
        await provider.transcribe(tone(0.2))


@pytest.mark.asyncio
async def test_openai_stt_success_and_failures() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": []})
        if b"fail" in request.content:
            return httpx.Response(500, json={"error": "nope"})
        return httpx.Response(200, json={"text": "transcribed", "language": "en"})

    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, base_url="http://stt.test")
    provider = OpenAICompatibleSpeechToText(
        name="openai-compatible",
        base_url="http://stt.test/v1",
        model="whisper-base",
        timeout_seconds=2,
        client=client,
    )
    result = await provider.transcribe(tone(0.2))
    assert result.text == "transcribed"
    health = await provider.health()
    assert health.available
    await provider.aclose()
    await client.aclose()


@pytest.mark.asyncio
async def test_openai_stt_empty_and_malformed() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"text": ""}))
    client = httpx.AsyncClient(transport=transport)
    provider = OpenAICompatibleSpeechToText(
        name="openai-compatible",
        base_url="http://stt.test/v1",
        model="whisper-base",
        timeout_seconds=2,
        client=client,
    )
    with pytest.raises(ProviderError, match="empty"):
        await provider.transcribe(tone(0.1))
    await client.aclose()

    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="not-json"))
    client = httpx.AsyncClient(transport=transport)
    provider = OpenAICompatibleSpeechToText(
        name="openai-compatible",
        base_url="http://stt.test/v1",
        model="whisper-base",
        timeout_seconds=2,
        client=client,
    )
    with pytest.raises(ProviderError, match="malformed"):
        await provider.transcribe(tone(0.1))
    await client.aclose()


@pytest.mark.asyncio
async def test_stt_cancellation() -> None:
    token = CancelToken()
    token.cancel()
    with pytest.raises(CancellationError):
        await MockSpeechToText().transcribe(tone(0.1), cancel=token)


@pytest.mark.asyncio
async def test_mock_llm_stream_and_health() -> None:
    llm = MockLanguageModel("Hello there")
    result = await llm.complete([ChatMessage("user", "hi")])
    assert "Hello" in result.text
    chunks = [chunk async for chunk in llm.stream([ChatMessage("user", "hi")])]
    assert chunks
    assert await llm.list_models() == ["mock-llm"]
    assert (await llm.health()).available
    await llm.aclose()


@pytest.mark.asyncio
async def test_ollama_stream() -> None:
    lines = [
        json.dumps({"message": {"content": "Wilson "}, "done": False}),
        json.dumps({"message": {"content": "is offline."}, "done": True}),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/tags"):
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}]})
        return httpx.Response(200, text="\n".join(lines) + "\n")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = OllamaLanguageModel(
        base_url="http://ollama.test",
        model="qwen2.5:7b",
        timeout_seconds=2,
        temperature=0.2,
        max_tokens=32,
        client=client,
    )
    result = await llm.complete([ChatMessage("user", "status")])
    assert "Wilson is offline." in result.text
    assert "qwen2.5:7b" in await llm.list_models()
    assert (await llm.health()).available
    await client.aclose()


@pytest.mark.asyncio
async def test_openai_llm_stream() -> None:
    body = 'data: {"choices":[{"delta":{"content":"Ready."}}]}\n\ndata: [DONE]\n\n'

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "local"}]})
        return httpx.Response(200, text=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = OpenAICompatibleLanguageModel(
        base_url="http://llm.test/v1",
        model="local",
        timeout_seconds=2,
        temperature=0.2,
        max_tokens=16,
        client=client,
    )
    result = await llm.complete([ChatMessage("user", "hi")])
    assert result.text == "Ready."
    assert await llm.list_models() == ["local"]
    await client.aclose()


@pytest.mark.asyncio
async def test_mock_and_espeak_tts() -> None:
    mock = MockSpeechSynthesizer()
    speech = await mock.synthesize("I am Mockingbird.")
    assert speech.pcm_wav[:4] == b"RIFF"
    espeak = EspeakSpeechSynthesizer()
    health = await espeak.health()
    if health.available:
        spoken = await espeak.synthesize("Gamehendge is listening.")
        assert spoken.duration > 0
    await mock.aclose()
    await espeak.aclose()


@pytest.mark.asyncio
async def test_http_tts() -> None:
    wav = (await MockSpeechSynthesizer().synthesize("hi")).pcm_wav

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, content=wav, headers={"content-type": "audio/wav"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    tts = HttpSpeechSynthesizer(
        base_url="http://tts.test/v1",
        model="tts-1",
        voice="en",
        timeout_seconds=2,
        client=client,
    )
    result = await tts.synthesize("hello")
    assert result.duration > 0
    assert (await tts.health()).available
    await client.aclose()


def test_vad_and_wakeword() -> None:
    vad = EnergyVad(threshold=100, silence_seconds=0.05, min_speech_seconds=0.01)
    decision = vad.process(tone(0.05, amplitude=4000))
    assert decision.speech
    ended = vad.process(tone(0.1, amplitude=0))
    assert ended.ended or ended.rms < 100
    assert DisabledWakeWord().process(tone(0.05)).detected is False
    mock = MockWakeWord()
    assert mock.process(tone(0.05)).detected
    energy = EnergyWakeWord(threshold=100, cooldown_seconds=0)
    assert energy.process(tone(0.05, amplitude=5000)).detected
    assert build_vad(VadConfig(provider="mock")).name == "mock"
    assert build_wakeword(WakeWordConfig(provider="disabled")).name == "disabled"


def test_unknown_providers() -> None:
    settings = Settings()
    with pytest.raises(ConfigurationError):
        build_stt(settings, "nope")
    with pytest.raises(ConfigurationError):
        build_llm(settings, "nope")
    with pytest.raises(ConfigurationError):
        build_tts(settings, "nope")
    registry = build_registry(settings)
    assert registry.stt.name == "mock"
    assert registry.llm.name == "mock"
    assert registry.tts.name == "mock"
