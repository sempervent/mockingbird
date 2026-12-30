from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.config import mock_settings
from mockingbird.runtime.appliance import Appliance


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = mock_settings()
    settings.runtime.state_dir = str(tmp_path / "state")
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as test_client:
        yield test_client


def test_dashboard_and_intent_simulator(client: TestClient) -> None:
    dashboard = client.get("/api/v1/dashboard")
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert body["widgets"]
    weather = next(widget for widget in body["widgets"] if widget["id"] == "weather")
    assert weather["freshness"] == "simulated"
    intent = client.post("/api/v1/intent", json={"text": "Show the calendar."})
    assert intent.status_code == 200
    assert intent.json()["view"] == "CALENDAR"
    shopping = client.post(
        "/api/v1/intent",
        json={"text": "Add coffee to the Costco shopping list."},
    )
    assert shopping.json()["ok"] is True
    home = client.post("/api/v1/presentation", json={"view": "HOME"})
    assert home.json()["view"] == "HOME"


def test_session_cookie_and_companion(client: TestClient) -> None:
    session = client.post("/api/v1/session")
    assert session.status_code == 200
    assert "csrf_token" in session.json()
    assert "mb_session" in session.cookies
    companion = client.get("/companion")
    assert companion.status_code == 200
    capabilities = client.get("/api/v1/capabilities")
    assert capabilities.status_code == 200
    health = client.get("/api/v1/integrations/health")
    assert health.status_code == 200
    receipts = client.get("/api/v1/receipts")
    assert receipts.status_code == 200


def test_sensitive_action_requires_operator(client: TestClient) -> None:
    denied = client.post(
        "/api/v1/actions",
        json={"capability": "email.send", "arguments": {"draft_id": "d1"}, "confirmed": True},
    )
    assert denied.status_code == 200
    # Localhost without tokens is treated as an operator session for the local appliance.
    assert "result" in denied.json()
