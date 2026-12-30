from __future__ import annotations

import logging

import httpx
import pytest

from mockingbird.config import ButterConfig
from mockingbird.conversation.authorization import reject_unauthorized_action
from mockingbird.conversation.intent import parse_intent
from mockingbird.errors import AuthorizationError, ProviderUnavailableError
from mockingbird.integrations.butter import ButterClient
from mockingbird.logging import StructuredFormatter
from mockingbird.providers.http import request_json


def test_plain_formatter_optional_fields() -> None:
    formatter = StructuredFormatter(json_logs=False, include_transcripts=False)
    record = logging.LogRecord("mockingbird", logging.INFO, __file__, 1, "hello", (), None)
    record.event = "boot"
    record.component = "runtime"
    record.correlation_id = "abc"
    record.provider = "mock"
    record.outcome = "ok"
    text = formatter.format(record)
    assert "cid=abc" in text
    assert "provider=mock" in text
    assert "outcome=ok" in text


def test_empty_intent_and_unconfirmed_action() -> None:
    assert parse_intent("   ") is None
    reject_unauthorized_action("hello", confirmed=False)
    with pytest.raises(AuthorizationError):
        reject_unauthorized_action("yes", confirmed=True)


@pytest.mark.asyncio
async def test_http_500_and_butter_enabled() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(503, text="down"))
    )
    with pytest.raises(ProviderUnavailableError):
        await request_json(client, "GET", "http://example.test", provider="test", timeout_seconds=1)
    await client.aclose()
    butter = ButterClient(ButterConfig(enabled=True, base_url="http://butter.invalid"))
    with pytest.raises(ProviderUnavailableError):
        await butter.observe()
