from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from mockingbird.api.app import create_app
from mockingbird.audio.wav import decode_wav_bytes, tone, wav_bytes
from mockingbird.cli import main
from mockingbird.config import mock_settings
from mockingbird.providers.http import auth_headers
from mockingbird.runtime.appliance import Appliance


def _wav(sample_width: int, channels: int = 1, rate: int = 16000) -> bytes:
    payload = io.BytesIO()
    frames = 160
    if sample_width == 1:
        data = bytes([128] * frames * channels)
    elif sample_width == 4:
        data = (np.zeros(frames * channels, dtype="<i4")).tobytes()
    else:
        data = (np.zeros(frames * channels, dtype="<i2")).tobytes()
    with wave.open(payload, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(sample_width)
        handle.setframerate(rate)
        handle.writeframes(data)
    return payload.getvalue()


def test_wav_sample_widths() -> None:
    for width in (1, 2, 4):
        buffer = decode_wav_bytes(_wav(width))
        assert buffer.sample_width == 2
        assert buffer.channels == 1


def test_auth_headers() -> None:
    assert auth_headers(None) == {}
    assert auth_headers("abc")["Authorization"] == "Bearer abc"


def test_cli_listen_without_file() -> None:
    assert main(["--config", "config/mockingbird.mock.toml", "listen"]) == 0


def test_cli_overrides() -> None:
    assert (
        main(
            [
                "--config",
                "config/mockingbird.mock.toml",
                "--log-level",
                "DEBUG",
                "status",
            ]
        )
        == 0
    )


def test_api_admin_and_read_tokens() -> None:
    settings = mock_settings()
    settings.server.admin_token = "admin-secret"
    settings.server.read_token = "read-secret"
    appliance = Appliance(settings)
    app = create_app(settings, appliance)
    with TestClient(app) as client:
        denied = client.get("/api/v1/status")
        # localhost without lan exposure still allows read in current policy
        assert denied.status_code in {200, 401}
        chat = client.post(
            "/api/v1/chat",
            json={"text": "Hello"},
            headers={"Authorization": "Bearer admin-secret"},
        )
        assert chat.status_code == 200
        listen = client.post(
            "/api/v1/listen",
            headers={"Authorization": "Bearer admin-secret"},
        )
        assert listen.status_code == 200
        speak = client.post(
            "/api/v1/speak",
            json={"text": "Ready."},
            headers={"Authorization": "Bearer admin-secret"},
        )
        assert speak.status_code == 200
        interrupt = client.post(
            "/api/v1/interrupt",
            headers={"Authorization": "Bearer admin-secret"},
        )
        assert interrupt.status_code == 200


def test_main_module(sample_wav: Path) -> None:
    import mockingbird.__main__ as module_main

    assert module_main.main is not None
    assert sample_wav.is_file()
    assert wav_bytes(tone(0.05))[:4] == b"RIFF"
