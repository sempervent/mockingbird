from __future__ import annotations

from pathlib import Path

from mockingbird.cli import main


def test_help() -> None:
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0


def test_doctor_mock(tmp_path: Path) -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "doctor"]) == 0


def test_devices() -> None:
    assert main(["devices"]) == 0


def test_listen_file(sample_wav: Path) -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "listen", "--file", str(sample_wav)]) == 0


def test_speak_mock() -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "speak", "I am Mockingbird."]) == 0


def test_chat_once() -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "chat", "--once", "Hello"]) == 0


def test_status_and_simulate_and_benchmark() -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "status"]) == 0
    assert main(["--config", str(config), "simulate"]) == 0
    assert main(["--config", str(config), "benchmark", "--iterations", "2"]) == 0


def test_missing_config() -> None:
    assert main(["--config", "/no/such/mockingbird.toml", "doctor"]) == 2
