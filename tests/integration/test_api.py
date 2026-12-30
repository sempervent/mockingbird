from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.config import mock_settings
from mockingbird.runtime.appliance import Appliance


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = mock_settings()
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as test_client:
        yield test_client


def test_health_ready_metrics_status(client: TestClient) -> None:
    health = client.get("/healthz")
    assert health.status_code == 200
    ready = client.get("/readyz")
    assert ready.status_code in {200, 503}
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert b"mockingbird_state" in metrics.content
    status = client.get("/api/v1/status")
    assert status.status_code == 200
    body = status.json()
    assert "admin_token" not in str(body)


def test_simulate_and_ui(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "Mockingbird" in page.text
    simulated = client.post("/api/v1/simulate")
    assert simulated.status_code == 200
    payload = simulated.json()
    assert payload["state"] == "IDLE"
    chat = client.post("/api/v1/chat", json={"text": "Hello"})
    assert chat.status_code == 200
    mute = client.post("/api/v1/mute")
    assert mute.json()["muted"] is True
    unmute = client.post("/api/v1/unmute")
    assert unmute.json()["muted"] is False


def test_notification_schema(client: TestClient) -> None:
    response = client.post(
        "/api/v1/notifications",
        json={
            "source": "wilson",
            "type": "build.completed",
            "title": "Build finished",
            "message": "The ARM64 compilation has completed.",
            "priority": "urgent",
        },
    )
    assert response.status_code == 200


def test_request_size_limit() -> None:
    settings = mock_settings()
    settings.server.max_request_bytes = 8
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        response = client.post("/api/v1/chat", json={"text": "this is too large for the limit"})
        assert response.status_code == 413
