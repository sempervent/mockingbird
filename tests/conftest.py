from __future__ import annotations

from pathlib import Path

import pytest

from mockingbird.audio.wav import tone, write_wav
from mockingbird.config import mock_settings
from mockingbird.logging import setup_logging
from mockingbird.runtime.appliance import Appliance


@pytest.fixture(autouse=True)
def _logging() -> None:
    setup_logging()


@pytest.fixture(autouse=True)
def _isolate_household_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOCKINGBIRD_TEST_STATE_DIR", str(tmp_path / "mb-state"))


@pytest.fixture
def settings(tmp_path: Path):
    configured = mock_settings()
    configured.runtime.state_dir = str(tmp_path / "state")
    return configured


@pytest.fixture
def appliance(settings):
    instance = Appliance(settings)
    yield instance
    instance.household.store.close()


@pytest.fixture
def sample_wav(tmp_path: Path) -> Path:
    path = tmp_path / "sample.wav"
    write_wav(path, tone(0.5, frequency=196.0, amplitude=5000))
    return path


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"
