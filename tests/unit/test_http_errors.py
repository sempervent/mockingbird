from __future__ import annotations

import httpx
import pytest

from mockingbird.audio.wav import tone
from mockingbird.errors import ProviderError, ProviderTimeoutError, ProviderUnavailableError
from mockingbird.providers.http import request_json
from mockingbird.providers.stt.openai_compat import OpenAICompatibleSpeechToText


@pytest.mark.asyncio
async def test_connection_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("nope", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderUnavailableError):
        await request_json(client, "GET", "http://example.test", provider="test", timeout_seconds=1)
    await client.aclose()


@pytest.mark.asyncio
async def test_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderTimeoutError):
        await request_json(client, "GET", "http://example.test", provider="test", timeout_seconds=1)
    await client.aclose()


@pytest.mark.asyncio
async def test_http_4xx() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(404, text="missing"))
    )
    with pytest.raises(ProviderError):
        await request_json(client, "GET", "http://example.test", provider="test", timeout_seconds=1)
    await client.aclose()


@pytest.mark.asyncio
async def test_stt_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OpenAICompatibleSpeechToText(
        name="auditus",
        base_url="http://pi-ai.gamehendge:8001/v1",
        model="whisper-base",
        timeout_seconds=1,
        client=client,
    )
    health = await provider.health()
    assert health.available is False
    with pytest.raises(ProviderUnavailableError):
        await provider.transcribe(tone(0.1))
    await client.aclose()
