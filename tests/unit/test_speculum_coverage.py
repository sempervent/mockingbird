from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.api.session import SessionStore
from mockingbird.cache.store import CacheService
from mockingbird.capabilities.registry import CapabilityRegistry
from mockingbird.config import (
    CalendarConfig,
    TodoistConfig,
    WeatherConfig,
    mock_settings,
)
from mockingbird.errors import MockingbirdError, ProviderError
from mockingbird.household.store import HouseholdStore
from mockingbird.integrations.external import CalDavClient, CalDavIntegration
from mockingbird.integrations.todoist import MockTodoistClient, TodoistClient, TodoistIntegration
from mockingbird.integrations.weather import WeatherIntegration
from mockingbird.presentation.controller import PresentationController
from mockingbird.runtime.appliance import Appliance


def test_registry_rejects_duplicates() -> None:
    registry = CapabilityRegistry()

    class Dummy:
        identifier = "dummy"
        display_name = "Dummy"
        provider_type = "test"

        def configuration_schema(self) -> dict:
            return {}

        def capabilities(self) -> list:
            return []

        def widgets(self) -> list[str]:
            return []

        def cache_policy(self) -> dict:
            return {}

        async def health(self):
            raise NotImplementedError

        async def execute(self, capability: str, arguments: dict) -> dict:
            return {}

    registry.register(Dummy())
    with pytest.raises(MockingbirdError):
        registry.register(Dummy())
    with pytest.raises(MockingbirdError):
        registry.capability("missing")
    with pytest.raises(MockingbirdError):
        registry.integration("missing")


@pytest.mark.asyncio
async def test_weather_unconfigured_and_live_paths(tmp_path: Path) -> None:
    store = HouseholdStore(tmp_path / "db.sqlite")
    cache = CacheService(store)
    weather = WeatherIntegration(WeatherConfig(), cache, demo_mode=False)
    snapshot = await weather.snapshot("home")
    assert snapshot["freshness"] == "unavailable"
    shown = await weather.execute("weather.show", {"location": "home"})
    assert shown["ok"] is False
    selected = await weather.execute("weather.select_location", {"location": "farm"})
    assert selected["ok"] is True
    alerts = await weather.execute("weather.alerts", {})
    assert alerts["ok"] is False
    health = await weather.health()
    assert health.available is False
    await weather.aclose()
    store.close()


@pytest.mark.asyncio
async def test_todoist_mock_and_missing_token() -> None:
    integration = TodoistIntegration(TodoistConfig(), demo_mode=True)
    projects = await integration.execute("todoist.projects", {})
    tasks = await integration.execute("todoist.tasks", {})
    created = await integration.execute("todoist.create", {"content": "Buy salt"})
    completed = await integration.execute("todoist.complete", {"task_id": created["data"]["id"]})
    assert projects["ok"] and tasks["ok"] and completed["ok"]
    health = await integration.health()
    assert health.authenticated is False
    client = TodoistClient(TodoistConfig())
    with pytest.raises(ProviderError):
        await client.list_projects()
    await client.aclose()
    mock = MockTodoistClient()
    with pytest.raises(ProviderError):
        await mock.update_task("missing", content="x")


@pytest.mark.asyncio
async def test_caldav_awaiting_credentials() -> None:
    integration = CalDavIntegration(CalendarConfig())
    health = await integration.health()
    assert health.available is False
    result = await integration.execute("caldav.agenda", {})
    assert result["ok"] is False
    client = CalDavClient(CalendarConfig(), None)
    with pytest.raises(ProviderError):
        await client.list_events()
    from mockingbird.errors import AuthorizationError

    with pytest.raises(AuthorizationError):
        await client.create_event()
    await client.aclose()


@pytest.mark.asyncio
async def test_external_mocks(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    appliance = Appliance(settings)
    for capability, arguments in (
        ("email.unread", {}),
        ("email.list", {}),
        ("email.search", {"query": "order"}),
        ("email.draft", {"subject": "Hello"}),
        ("media.next", {}),
        ("media.previous", {}),
        ("media.volume", {"volume": 20}),
        ("media.device", {"device": "Mockingbird"}),
        ("youtube.search", {"query": "weather"}),
        ("youtube.play", {"video_id": "abc", "title": "Clip"}),
        ("youtube.queue", {}),
        ("hass.entities", {}),
        ("hass.state", {"entity_id": "sensor.kitchen_temperature"}),
        ("hass.light", {"entity_id": "light.porch", "state": "on"}),
        ("gamehendge.show", {}),
        ("notifications.list", {}),
        ("chores.show", {}),
        ("reminders.show", {}),
        ("todoist.update", {"task_id": "t1", "content": "Buy grain"}),
        ("presentation.back", {}),
        ("presentation.dim", {"brightness": 0.5}),
        ("weather.forecast", {"period": "hourly"}),
        ("weather.current", {}),
        ("briefing.read", {"kind": "morning"}),
        ("calendar.agenda", {"date": "today"}),
    ):
        payload = await appliance.household.execute_capability(
            capability,
            arguments,
            operator_authenticated=True,
            confirmed=True,
        )
        assert "result" in payload
    denied_lock = await appliance.household.execute_capability(
        "hass.lock",
        {"entity_id": "lock.front_door", "state": "unlocked"},
        operator_authenticated=False,
    )
    assert denied_lock["result"]["ok"] is False
    await appliance.stop()


def test_session_expiry_and_csrf() -> None:
    store = SessionStore(ttl_seconds=0.0)
    session = store.create("admin")
    assert store.get(session.session_id) is None
    live = SessionStore(ttl_seconds=30)
    created = live.create("read")
    assert live.get(created.session_id) is not None
    assert live.csrf_ok(created, created.csrf_token) is True
    assert live.csrf_ok(created, "nope") is False


def test_lan_session_required(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    settings.server.lan_exposure = True
    settings.server.read_token = "read-token"
    settings.server.admin_token = "admin-token"
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        denied = client.get("/api/v1/dashboard")
        assert denied.status_code == 401
        session = client.post("/api/v1/session", headers={"Authorization": "Bearer read-token"})
        assert session.status_code == 200
        allowed = client.get("/api/v1/dashboard")
        assert allowed.status_code == 200
        blocked = client.post("/api/v1/intent", json={"text": "Go home."})
        assert blocked.status_code in {401, 403}


def test_unknown_view() -> None:
    controller = PresentationController()
    with pytest.raises(ValueError):
        controller.show("NOPE")
    with pytest.raises(ValueError):
        controller.set_profile("nope")
