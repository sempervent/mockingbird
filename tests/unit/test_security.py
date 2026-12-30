from __future__ import annotations

import pytest

from mockingbird.config import ButterConfig, MonitoringConfig
from mockingbird.conversation.authorization import (
    reject_unauthorized_action,
    spoken_yes_is_insufficient,
)
from mockingbird.errors import AuthorizationError
from mockingbird.integrations.butter import ButterClient, MockButterClient
from mockingbird.integrations.prometheus import PrometheusClient
from mockingbird.providers.llm.sanitize import looks_like_tool_proposal, sanitize_spoken_text


def test_sanitize_strips_hidden_reasoning() -> None:
    raw = "<think>secret plan</think> Wilson is offline."
    assert sanitize_spoken_text(raw) == "Wilson is offline."


def test_tool_json_is_not_spoken() -> None:
    raw = '{"tool": "shell", "arguments": "reboot"}'
    assert "cannot carry out" in sanitize_spoken_text(raw)


def test_unauthorized_actions() -> None:
    with pytest.raises(AuthorizationError):
        reject_unauthorized_action("please ansible-playbook site.yml")
    with pytest.raises(AuthorizationError):
        reject_unauthorized_action('{"tool_call": "ssh wilson"}')


def test_spoken_yes_is_not_authorization() -> None:
    assert spoken_yes_is_insufficient("yes")
    with pytest.raises(AuthorizationError):
        reject_unauthorized_action("yes", confirmed=True)


@pytest.mark.asyncio
async def test_butter_refuses_execution() -> None:
    client = ButterClient(ButterConfig())
    observation = await client.observe()
    assert observation.available is False
    with pytest.raises(AuthorizationError):
        await client.execute("reboot wilson")
    mock = MockButterClient()
    with pytest.raises(AuthorizationError):
        await mock.execute("anything")


@pytest.mark.asyncio
async def test_prometheus_rejects_arbitrary_query() -> None:
    client = PrometheusClient(MonitoringConfig(enabled=False))
    from mockingbird.errors import ProviderError

    with pytest.raises(ProviderError):
        await client.query("drop_all", None)
    await client.aclose()


def test_looks_like_tool_proposal() -> None:
    assert looks_like_tool_proposal("please run ansible-playbook")
