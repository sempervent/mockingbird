from __future__ import annotations

from pathlib import Path

import pytest

from mockingbird.config import ConfigurationError, load_settings, mock_settings, redact_secrets
from mockingbird.errors import ConfigurationError as ConfigError


def test_defaults_are_mock_and_private() -> None:
    settings = load_settings(environ={})
    assert settings.stt.provider == "mock"
    assert settings.privacy.retain_audio is False
    assert settings.server.host == "127.0.0.1"


def test_file_overrides_defaults(tmp_path: Path) -> None:
    path = tmp_path / "mockingbird.toml"
    path.write_text('[llm]\nprovider = "ollama"\nmodel = "qwen2.5:7b"\n', encoding="utf-8")
    settings = load_settings(config_path=path, environ={})
    assert settings.llm.provider == "ollama"
    assert settings.llm.model == "qwen2.5:7b"
    assert settings.stt.provider == "mock"


def test_env_overrides_file(tmp_path: Path) -> None:
    path = tmp_path / "mockingbird.toml"
    path.write_text('[llm]\nmodel = "from-file"\n', encoding="utf-8")
    settings = load_settings(
        config_path=path,
        environ={"MOCKINGBIRD_LLM__MODEL": "from-env"},
    )
    assert settings.llm.model == "from-env"


def test_cli_overrides_env(tmp_path: Path) -> None:
    path = tmp_path / "mockingbird.toml"
    path.write_text('[llm]\nmodel = "from-file"\n', encoding="utf-8")
    settings = load_settings(
        config_path=path,
        environ={"MOCKINGBIRD_LLM__MODEL": "from-env"},
        cli_overrides={"llm": {"model": "from-cli"}},
    )
    assert settings.llm.model == "from-cli"


def test_secret_file(tmp_path: Path) -> None:
    secret = tmp_path / "token"
    secret.write_text("s3cret-token\n", encoding="utf-8")
    settings = load_settings(
        environ={},
        cli_overrides={"server": {"admin_token_file": str(secret)}},
    )
    assert settings.server.admin_token == "s3cret-token"
    redacted = settings.redacted_dict()
    assert redacted["server"]["admin_token"] == "***"


def test_missing_secret_file() -> None:
    with pytest.raises(ConfigurationError):
        load_settings(environ={}, cli_overrides={"server": {"admin_token_file": "/no/such/token"}})


def test_invalid_toml(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("[[[", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_settings(config_path=path, environ={})


def test_lan_bind_requires_flag() -> None:
    with pytest.raises(ConfigurationError):
        load_settings(environ={}, cli_overrides={"server": {"host": "0.0.0.0"}})  # noqa: S104


def test_mock_settings_need_no_network() -> None:
    settings = mock_settings()
    assert settings.audio.backend == "mock"
    assert settings.runtime.demo_mode is True


def test_redact_nested_secrets() -> None:
    payload = redact_secrets({"llm": {"api_key": "abc"}, "ok": 1})
    assert payload["llm"]["api_key"] == "***"
    assert payload["ok"] == 1
