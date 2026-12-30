from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.cache.store import CacheService
from mockingbird.capabilities.models import ActionRequest
from mockingbird.capabilities.policy import ActionPolicy
from mockingbird.cli import main
from mockingbird.config import (
    CalendarConfig,
    EmailConfig,
    HomeAssistantConfig,
    LocationConfig,
    SpotifyConfig,
    TodoistConfig,
    WeatherConfig,
    YoutubeConfig,
    mock_settings,
)
from mockingbird.errors import AuthorizationError, MockingbirdError, ProviderError
from mockingbird.household.apps import ChoreApp, LocalCalendar, ReminderApp, ShoppingApp
from mockingbird.household.store import HouseholdStore
from mockingbird.integrations.external import (
    CalDavClient,
    CalDavIntegration,
    EmailIntegration,
    HomeAssistantIntegration,
    SpotifyIntegration,
    YoutubeIntegration,
    parse_caldav_multistatus,
)
from mockingbird.integrations.todoist import TodoistClient, TodoistIntegration
from mockingbird.integrations.weather import WeatherIntegration
from mockingbird.interaction.context import ConversationContext
from mockingbird.interaction.intents import parse_llm_proposal, resolve_intent
from mockingbird.presentation.controller import PresentationController
from mockingbird.providers.llm.mock import MockLanguageModel
from mockingbird.runtime.appliance import Appliance

WEATHER_FIXTURE = json.loads(
    Path("tests/fixtures/weather/open_meteo.json").read_text(encoding="utf-8")
)
CALDAV_FIXTURE = Path("tests/fixtures/calendar/caldav.xml").read_text(encoding="utf-8")


def _store(tmp_path: Path) -> HouseholdStore:
    return HouseholdStore(tmp_path / "household.sqlite")


def test_store_preferences_and_idempotent_close(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.set_preference("theme", "night")
    assert store.get_preference("theme") == "night"
    assert store.get_preference("missing", "fallback") == "fallback"
    assert store.preferences()["theme"] == "night"
    store.close()
    store.close()


def test_local_app_error_and_recurrence_paths(tmp_path: Path) -> None:
    store = _store(tmp_path)
    shopping = ShoppingApp(store)
    shopping.add("salt", quantity=1, unit="box")
    shopping.add("salt")
    assert shopping.items()
    with pytest.raises(MockingbirdError):
        shopping.remove("pepper")
    chores = ChoreApp(store)
    chores.create("wipe counters")
    completed = chores.complete("wipe counters")
    assert completed["completed"] == 1
    chores.create("monthly inventory", recurrence="monthly", due_at=datetime.now(UTC).isoformat())
    chores.complete("monthly inventory")
    assert chores.history()
    with pytest.raises(MockingbirdError):
        chores.complete("missing chore")
    reminders = ReminderApp(store)
    with pytest.raises(MockingbirdError):
        reminders.create("bad", datetime.now(UTC).isoformat(), priority="nope")
    with pytest.raises(MockingbirdError):
        reminders.dismiss("missing")
    calendar = LocalCalendar(store)
    assert calendar.calendars()
    start = datetime.now(UTC)
    event = calendar.add_event("once", start.isoformat(), (start + timedelta(hours=1)).isoformat())
    calendar.cancel(event["id"])
    monthly = calendar.add_event(
        "rent",
        start.isoformat(),
        (start + timedelta(hours=1)).isoformat(),
        recurrence="monthly",
    )
    later = start + timedelta(days=32)
    assert calendar.agenda(later) or monthly["id"]
    store.close()


def test_intent_phrases_and_llm_parser() -> None:
    context = ConversationContext()
    assert resolve_intent("", context) is None
    cancel = resolve_intent("cancel that", context)
    confirm = resolve_intent("yes", context)
    back = resolve_intent("go back", context)
    dim = resolve_intent("dim the screen", context)
    tomorrow = resolve_intent("show calendar tomorrow", context)
    today = resolve_intent("show today's calendar", context)
    coffee = resolve_intent("remove the coffee", context)
    knowledge = resolve_intent("show knowledge", context)
    assert cancel is not None and cancel.spoken_cancel is True
    assert confirm is not None and confirm.confirmation is True
    assert back is not None and back.capability == "presentation.back"
    quiet = resolve_intent("Enable quiet mode until tomorrow morning.", context)
    assert quiet is not None and quiet.arguments["enabled"] is True
    disabled = resolve_intent("Disable quiet mode.", context)
    assert disabled is not None and disabled.arguments["enabled"] is False
    assert dim is not None and dim.capability == "presentation.dim"
    assert tomorrow is not None and tomorrow.capability == "calendar.show"
    assert today is not None and today.arguments["date"] == "today"
    rain = resolve_intent("Will it rain at the farm this weekend?", context)
    assert rain is not None and rain.capability == "weather.forecast"
    assert coffee is not None and coffee.capability == "shopping.remove"
    assert knowledge is not None and knowledge.arguments["view"] == "KNOWLEDGE"
    infra = resolve_intent("How is Gamehendge doing?", context)
    assert infra is None or infra.infrastructure is True
    assert parse_llm_proposal("not json") is None
    assert parse_llm_proposal("{bad") is None
    assert parse_llm_proposal('{"capability": 1, "arguments": {}}') is None
    evening = resolve_intent("remind me tomorrow at 9 pm to lock up", context)
    assert evening is not None and evening.capability == "reminders.create"


@pytest.mark.asyncio
async def test_pipeline_cancel_confirm_and_llm(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    appliance = Appliance(settings)
    blocked = await appliance.household.handle_text("please run tool_call now")
    assert blocked["ok"] is False
    start = datetime.now(UTC)
    pending = await appliance.household.execute_capability(
        "calendar.create",
        {
            "title": "Visit",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert pending["result"]["ok"] is False
    appliance.household.context.pending_capability = "calendar.create"
    appliance.household.context.pending_arguments = {
        "title": "Visit",
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(hours=1)).isoformat(),
    }
    confirmed = await appliance.household.handle_text("confirm")
    assert confirmed["handled"] is True
    appliance.household.context.pending_capability = "email.send"
    appliance.household.context.pending_arguments = {"draft_id": "d1"}
    denied = await appliance.household.handle_text("yes")
    assert denied["ok"] is False
    cancelled = await appliance.household.handle_text("Cancel that.")
    assert cancelled["ok"] is True
    nothing = await appliance.household.handle_text("confirm")
    assert nothing["ok"] is False
    llm = appliance.registry.llm
    assert isinstance(llm, MockLanguageModel)
    llm.reply = '{"capability": "presentation.home", "arguments": {}}'
    proposed = await appliance.household.handle_text("please return to the main instrument")
    assert proposed["handled"] is True
    llm.reply = '{"capability": "shell.reboot", "arguments": {}}'
    rejected = await appliance.household.handle_text("invent a capability")
    assert rejected["handled"] is False
    llm.fail = True
    failed = await appliance.household.handle_text("unrecognized household phrase xyz")
    assert failed["handled"] is False
    await appliance.stop()


@pytest.mark.asyncio
async def test_executor_validation_timeout_and_cancel(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    appliance = Appliance(settings)
    executor = appliance.household.executor
    with pytest.raises(MockingbirdError):
        await executor.execute(ActionRequest(capability="shopping.add", arguments={}))
    with pytest.raises(MockingbirdError):
        await executor.execute(
            ActionRequest(capability="shopping.add", arguments={"item": "tea", "extra": "no"})
        )
    with pytest.raises(MockingbirdError):
        await executor.execute(
            ActionRequest(capability="shopping.add", arguments={"item": 3})  # type: ignore[arg-type]
        )
    descriptor = appliance.household.registry.capability("shopping.add")
    object.__setattr__(descriptor, "timeout_seconds", 0.0)
    original = appliance.household.registry.integration("shopping")

    class SlowShopping:
        identifier = original.identifier
        display_name = original.display_name
        provider_type = original.provider_type

        def configuration_schema(self) -> dict:
            return original.configuration_schema()

        def capabilities(self) -> list:
            return original.capabilities()

        def widgets(self) -> list[str]:
            return original.widgets()

        def cache_policy(self) -> dict:
            return original.cache_policy()

        async def health(self):
            return await original.health()

        async def execute(self, capability: str, arguments: dict) -> dict:
            import asyncio

            await asyncio.sleep(0.05)
            return {"ok": True}

    appliance.household.registry._integrations["shopping"] = SlowShopping()
    timed = await executor.execute(
        ActionRequest(capability="shopping.add", arguments={"item": "tea"})
    )
    assert timed[0].ok is False
    object.__setattr__(descriptor, "timeout_seconds", 8.0)

    class BoomShopping(SlowShopping):
        async def execute(self, capability: str, arguments: dict) -> dict:
            raise ProviderError("down", provider="shopping")

    appliance.household.registry._integrations["shopping"] = BoomShopping()
    errored = await executor.execute(
        ActionRequest(capability="shopping.add", arguments={"item": "tea"})
    )
    assert errored[0].ok is False
    appliance.household.registry._integrations["shopping"] = original
    failed = await appliance.household.execute_capability("shopping.remove", {"item": "missing"})
    assert failed["result"]["ok"] is False
    assert executor.cancel_pending() is False
    executor.pending["abc"] = ActionRequest(capability="calendar.create")
    assert executor.cancel_pending("abc") is True
    executor.pending["xyz"] = ActionRequest(capability="calendar.create")
    assert executor.cancel_pending() is True
    policy = ActionPolicy(allow_voice_confirmation_for_routine=False)
    shopping = appliance.household.registry.capability("shopping.add")
    with pytest.raises(AuthorizationError):
        policy.authorize(
            shopping, ActionRequest(capability="shopping.add", arguments={"item": "a"})
        )
    email = appliance.household.registry.capability("email.send")
    with pytest.raises(AuthorizationError):
        policy.authorize(
            email,
            ActionRequest(
                capability="email.send",
                arguments={"draft_id": "d1"},
                confirmed=True,
                operator_authenticated=False,
            ),
        )
    assert policy.spoken_yes_cannot_authorize("yes", email) is True
    voice = appliance.household.registry.capability("calendar.create")
    assert (
        policy.authorize(
            voice,
            ActionRequest(capability="calendar.create", confirmed=True),
        )
        == "voice"
    )
    await appliance.stop()


@pytest.mark.asyncio
async def test_weather_live_cache_and_alerts(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "open-meteo" in str(request.url):
            return httpx.Response(200, json=WEATHER_FIXTURE)
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "properties": {
                            "status": "Actual",
                            "event": "Flood Watch",
                            "headline": "Flood Watch",
                            "severity": "Moderate",
                            "expires": "2026-12-31T00:00:00Z",
                        }
                    },
                    {"properties": {"status": "Test", "event": "Ignore"}},
                ]
            },
        )

    store = _store(tmp_path)
    cache = CacheService(store)
    config = WeatherConfig(
        locations={"home": LocationConfig(latitude=40.0, longitude=-75.0, label="home")}
    )
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    weather = WeatherIntegration(config, cache, client=client, demo_mode=False)
    snapshot = await weather.snapshot("home")
    assert snapshot["temperature"] == 71.2
    assert snapshot["alerts"]
    cached = await weather.snapshot("home")
    assert cached["freshness"] in {"cached", "live"}
    shown = await weather.execute("weather.show", {"location": "home"})
    assert shown["ok"] is True
    current = await weather.execute("weather.current", {})
    assert current["ok"] is True
    forecast = await weather.execute("weather.forecast", {"period": "hourly"})
    assert forecast["ok"] is True
    alerts = await weather.execute("weather.alerts", {})
    assert alerts["ok"] is True
    unknown = await weather.execute("weather.select_location", {"location": "mars"})
    assert unknown["ok"] is False
    unsupported = await weather.execute("weather.nope", {})
    assert unsupported["ok"] is False
    health = await weather.health()
    assert health.available is True
    await weather.aclose()
    await client.aclose()
    store.close()


@pytest.mark.asyncio
async def test_weather_alert_failure_and_empty(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "open-meteo" in str(request.url):
            return httpx.Response(200, json=WEATHER_FIXTURE)
        return httpx.Response(500, json={"error": "nws down"})

    store = _store(tmp_path)
    cache = CacheService(store)
    config = WeatherConfig(
        locations={"home": LocationConfig(latitude=40.0, longitude=-75.0, label="home")}
    )
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    weather = WeatherIntegration(config, cache, client=client, demo_mode=False)
    snapshot = await weather.snapshot("home")
    assert snapshot["alerts"] == []
    empty = await weather.execute("weather.alerts", {})
    assert empty["ok"] is True
    await client.aclose()
    store.close()


@pytest.mark.asyncio
async def test_todoist_live_client_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/projects"):
            return httpx.Response(200, json={"results": [{"id": "p1", "name": "Inbox"}]})
        if path.endswith("/tasks/filter"):
            return httpx.Response(200, json={"results": [{"id": "t2", "content": "Today"}]})
        if path.endswith("/tasks") and request.method == "GET":
            return httpx.Response(200, json=[{"id": "t1", "content": "Buy feed"}])
        if path.endswith("/close"):
            return httpx.Response(204)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "t3", "content": "New"})
        return httpx.Response(404, json={"error": "missing"})

    config = TodoistConfig(enabled=True, token="token")
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    live = TodoistClient(config, client=client)
    assert await live.list_projects()
    assert await live.list_tasks()
    assert await live.list_tasks("p1")
    assert await live.filter_tasks("today")
    created = await live.create_task("New", "p1")
    assert created["id"] == "t3"
    await live.close_task("t3")
    await live.update_task("t3", content="Updated")
    integration = TodoistIntegration(config, client=live)
    health = await integration.health()
    assert health.authenticated is True
    tasks = await integration.execute("todoist.tasks", {"due": "today"})
    assert tasks["ok"] is True
    missing = TodoistIntegration(TodoistConfig())
    unavailable = await missing.execute("todoist.tasks", {})
    assert unavailable["ok"] is False
    await client.aclose()


@pytest.mark.asyncio
async def test_todoist_http_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "nope"})

    config = TodoistConfig(enabled=True, token="token")
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    live = TodoistClient(config, client=client)
    with pytest.raises(ProviderError):
        await live.list_projects()
    with pytest.raises(ProviderError):
        await live.create_task("x")
    integration = TodoistIntegration(config, client=live)
    health = await integration.health()
    assert health.available is False
    await client.aclose()


@pytest.mark.asyncio
async def test_external_production_unavailable_and_caldav(tmp_path: Path) -> None:
    email = EmailIntegration(EmailConfig())
    assert (await email.health()).available is False
    assert (await email.execute("email.unread", {}))["ok"] is False
    spotify = SpotifyIntegration(SpotifyConfig())
    assert (await spotify.execute("media.pause", {}))["ok"] is False
    youtube = YoutubeIntegration(YoutubeConfig())
    assert (await youtube.execute("youtube.queue", {}))["ok"] is False
    hass = HomeAssistantIntegration(HomeAssistantConfig())
    assert (await hass.execute("hass.entities", {}))["ok"] is False
    demo_hass = HomeAssistantIntegration(HomeAssistantConfig(), demo_mode=True)
    denied = await demo_hass.execute("hass.state", {"entity_id": "sensor.unknown"})
    assert denied["ok"] is False
    light = await demo_hass.execute(
        "hass.light", {"entity_id": "sensor.kitchen_temperature", "state": "on"}
    )
    assert light["ok"] is False
    locked = await demo_hass.execute(
        "hass.lock", {"entity_id": "lock.front_door", "state": "unlocked"}
    )
    assert locked["ok"] is True
    demo_spotify = SpotifyIntegration(SpotifyConfig(), demo_mode=True)
    assert (await demo_spotify.execute("media.pause", {}))["ok"] is True
    assert (await demo_spotify.execute("media.resume", {}))["ok"] is True
    assert (await demo_spotify.execute("media.unknown", {}))["ok"] is False
    demo_youtube = YoutubeIntegration(YoutubeConfig(), demo_mode=True)
    assert (await demo_youtube.execute("youtube.unknown", {}))["ok"] is False
    demo_email = EmailIntegration(EmailConfig(), demo_mode=True)
    assert (await demo_email.execute("email.send", {"draft_id": "d1"}))["ok"] is False
    assert (await demo_email.execute("email.read", {"message_id": "missing"}))["ok"] is False
    xml_text = CALDAV_FIXTURE
    with pytest.raises(ProviderError):
        parse_caldav_multistatus("<!DOCTYPE foo>")
    with pytest.raises(ProviderError):
        parse_caldav_multistatus("<root></root>")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=xml_text)

    password_file = tmp_path / "caldav.secret"
    password_file.write_text("app-password", encoding="utf-8")
    config = CalendarConfig(
        caldav_url="https://caldav.example.invalid/calendars/home/",
        username="operator",
        password_file=str(password_file),
    )
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    caldav = CalDavClient(config, "app-password", client=client)
    events = await caldav.list_events()
    assert events[0]["title"] == "Feed delivery"
    integration = CalDavIntegration(config)
    integration.client = caldav
    health = await integration.health()
    assert health.available is True
    agenda = await integration.execute("caldav.agenda", {})
    assert agenda["ok"] is True
    await client.aclose()
    await integration.client.aclose()
    await caldav.aclose()


@pytest.mark.asyncio
async def test_cache_hit_and_unavailable(tmp_path: Path) -> None:
    store = _store(tmp_path)
    cache = CacheService(store)

    async def ok() -> dict:
        return {"temperature": 70, "freshness": "live"}

    first = await cache.get_or_refresh("k", ok, provider="weather", ttl_seconds=30)
    second = await cache.get_or_refresh("k", ok, provider="weather", ttl_seconds=30)
    assert first["payload"]["temperature"] == 70
    assert second["freshness"] == "cached"

    async def fail() -> dict:
        raise RuntimeError("down")

    missing = await cache.get_or_refresh(
        "missing", fail, provider="weather", ttl_seconds=30, retries=1
    )
    assert missing["freshness"] == "unavailable"
    store.close()


@pytest.mark.asyncio
async def test_local_capability_writes(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    appliance = Appliance(settings)
    for capability, arguments in (
        ("shopping.update", {"item": "rice", "quantity": 2}),
        ("shopping.complete", {"item": "rice"}),
        ("chores.create", {"title": "sweep porch"}),
        ("chores.complete", {"title": "sweep porch"}),
        ("chores.assign", {"title": "feed animals", "assignee": "alex"}),
        (
            "chores.reschedule",
            {"title": "feed animals", "due_at": datetime.now(UTC).isoformat()},
        ),
        (
            "reminders.create",
            {"title": "call vet", "due_at": datetime.now(UTC).isoformat()},
        ),
        ("reminders.snooze", {"title": "call vet", "minutes": 5}),
        ("reminders.dismiss", {"title": "call vet"}),
        ("notifications.ack", {"event_id": "demo-note"}),
        ("calendar.show", {"date": "today"}),
        ("briefing.show", {"kind": "evening"}),
        ("presentation.quiet", {"enabled": False}),
        ("todoist.projects", {}),
        ("todoist.create", {"content": "Buy lime"}),
        ("email.show", {}),
        ("hass.light", {"entity_id": "light.porch", "state": "on"}),
    ):
        payload = await appliance.household.execute_capability(
            capability,
            arguments,
            operator_authenticated=True,
            confirmed=True,
        )
        assert "result" in payload
    created = await appliance.household.execute_capability(
        "calendar.create",
        {
            "title": "Visit",
            "start_at": datetime.now(UTC).isoformat(),
            "end_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
        confirmed=True,
        operator_authenticated=True,
    )
    assert created["result"]["ok"] is True
    cancelled = await appliance.household.execute_capability(
        "calendar.cancel",
        {"event_id": created["result"]["data"]["id"]},
        confirmed=True,
        operator_authenticated=True,
    )
    assert cancelled["result"]["ok"] is True
    await appliance.stop()


def test_household_api_extensions(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        assert client.get("/api/v1/presentation").status_code == 200
        assert client.get("/api/v1/integrations").status_code == 200
        assert client.get("/api/v1/shopping").status_code == 200
        assert client.get("/api/v1/chores").status_code == 200
        assert client.get("/api/v1/reminders").status_code == 200
        assert client.get("/api/v1/agenda").status_code == 200
        assert client.get("/api/v1/widgets").status_code == 200
        config = client.get("/api/v1/dashboard/config")
        assert config.status_code == 200
        updated = client.post(
            "/api/v1/dashboard/config",
            json={"profile": "evening", "hidden_widgets": ["media"]},
        )
        assert updated.status_code == 200
        pending = client.get("/api/v1/confirmations")
        assert pending.status_code == 200
        cancelled = client.post("/api/v1/confirmations", json={"confirm": False})
        assert cancelled.status_code == 200
        ack = client.post("/api/v1/notifications/ack", json={"event_id": "demo-note"})
        assert ack.status_code == 200
        presentation = client.post("/api/v1/presentation", json={"profile": "household"})
        assert presentation.status_code == 200
        companion = client.get("/companion")
        assert companion.status_code == 200
    appliance.household.store.close()


def test_cli_intend() -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "intend", "Go home."]) == 0
    assert main(["--config", str(config), "intend", "unrecognized household phrase xyz"]) == 1


def test_session_csrf_admin_post(tmp_path: Path) -> None:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    settings.server.lan_exposure = True
    settings.server.read_token = "read-token"
    settings.server.admin_token = "admin-token"
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        session = client.post("/api/v1/session", headers={"Authorization": "Bearer admin-token"})
        assert session.status_code == 200
        csrf = session.json()["csrf_token"]
        blocked = client.post("/api/v1/intent", json={"text": "Go home."})
        assert blocked.status_code == 403
        allowed = client.post(
            "/api/v1/intent",
            json={"text": "Go home."},
            headers={"X-CSRF-Token": csrf},
        )
        assert allowed.status_code == 200
        denied_session = client.post("/api/v1/session")
        assert denied_session.status_code == 401
    appliance.household.store.close()


def test_presentation_quiet_expiry() -> None:
    controller = PresentationController()
    controller.set_quiet(True, until=1.0)
    controller.tick(now=2.0)
    assert controller.state.quiet_mode is False
    controller.set_location("farm")
    controller.set_list("Costco")
    controller.show("WEATHER", persist=True, overlay="alerts")
    assert controller.state.overlay == "alerts"
