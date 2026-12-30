"""Typed configuration with explicit precedence.

Precedence, lowest to highest:

    defaults < configuration file < environment variables < CLI arguments
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mockingbird.errors import ConfigurationError

ProviderName = str
AudioBackend = Literal["alsa", "mock", "sounddevice"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class DeviceConfig(BaseModel):
    name: str = "mockingbird"
    site: str = "home"


class AudioConfig(BaseModel):
    backend: AudioBackend = "mock"
    capture_device: str = "default"
    playback_device: str = "default"
    sample_rate: int = 16000
    channels: int = 1
    sample_width: int = 2
    max_utterance_seconds: float = 20.0
    capture_timeout_seconds: float = 25.0
    max_upload_bytes: int = 10 * 1024 * 1024
    silence_rms_threshold: float = 250.0
    clipping_peak_threshold: int = 32700
    retain_temp_audio: bool = False

    @field_validator("sample_rate")
    @classmethod
    def _sample_rate(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("sample_rate must be positive")
        return value

    @field_validator("channels")
    @classmethod
    def _channels(cls, value: int) -> int:
        if value < 1:
            raise ValueError("channels must be at least 1")
        return value


class RetryConfig(BaseModel):
    attempts: int = 2
    backoff_seconds: float = 0.4

    @field_validator("attempts")
    @classmethod
    def _attempts(cls, value: int) -> int:
        if value < 1:
            raise ValueError("retry attempts must be at least 1")
        return value


class SttConfig(BaseModel):
    provider: ProviderName = "mock"
    fallback_provider: ProviderName | None = None
    base_url: str = "http://127.0.0.1:8001/v1"
    model: str = "whisper-base"
    language: str = "en"
    timeout_seconds: float = 30.0
    api_key: str | None = None
    api_key_file: str | None = None
    mock_text: str = "How is Gamehendge doing?"
    retry: RetryConfig = Field(default_factory=RetryConfig)


class LlmConfig(BaseModel):
    provider: ProviderName = "mock"
    fallback_provider: ProviderName | None = None
    base_url: str = "http://poster_nutbag.gamehendge:11434"
    model: str = "qwen2.5:7b"
    timeout_seconds: float = 120.0
    api_key: str | None = None
    api_key_file: str | None = None
    temperature: float = 0.4
    max_tokens: int = 256
    max_history_turns: int = 8
    system_prompt: str = (
        "You are Mockingbird, the voice interface to Gamehendge. "
        "Speak naturally, concisely, and accurately. You do not invent "
        "infrastructure status, claim actions you have not performed, or "
        "execute unauthorized operations. When information is unavailable, say so."
    )
    mock_reply: str = "Gamehendge is reachable. I am Mockingbird."
    retry: RetryConfig = Field(default_factory=RetryConfig)


class TtsConfig(BaseModel):
    provider: ProviderName = "mock"
    fallback_provider: ProviderName | None = None
    base_url: str = "http://127.0.0.1:8002/v1"
    model: str = "tts-1"
    voice: str = "en"
    speed: int = 155
    volume: int = 100
    timeout_seconds: float = 30.0
    api_key: str | None = None
    api_key_file: str | None = None
    espeak_binary: str = "espeak-ng"
    retry: RetryConfig = Field(default_factory=RetryConfig)


class WakeWordConfig(BaseModel):
    provider: ProviderName = "disabled"
    enabled: bool = False
    phrase: str = "hey jarvis"
    model_path: str | None = None
    keywords_file: str | None = None
    threshold: float = 0.5
    keywords_score: float = 1.5
    cooldown_seconds: float = 2.0
    energy_threshold: float = 1800.0
    preroll_ms: int = 1000
    post_playback_cooldown_ms: int = 500
    detector_frame_ms: int = 30
    buffer_seconds: float = 5.0
    num_threads: int = 1
    use_int8: bool = True
    num_trailing_blanks: int = 8
    eval_trailing_silence_ms: int = 800

    @field_validator("threshold")
    @classmethod
    def _threshold(cls, value: float) -> float:
        if value < 0:
            raise ValueError("threshold must be non-negative")
        return value

    @field_validator("keywords_score")
    @classmethod
    def _keywords_score(cls, value: float) -> float:
        if value < 0:
            raise ValueError("keywords_score must be non-negative")
        return value

    @field_validator("cooldown_seconds")
    @classmethod
    def _cooldown(cls, value: float) -> float:
        if value < 0:
            raise ValueError("cooldown_seconds must be non-negative")
        return value

    @field_validator("preroll_ms")
    @classmethod
    def _preroll(cls, value: int) -> int:
        if value < 0 or value > 5000:
            raise ValueError("preroll_ms must be between 0 and 5000")
        return value

    @field_validator("post_playback_cooldown_ms")
    @classmethod
    def _post_playback(cls, value: int) -> int:
        if value < 0 or value > 10000:
            raise ValueError("post_playback_cooldown_ms must be between 0 and 10000")
        return value

    @field_validator("detector_frame_ms")
    @classmethod
    def _detector_frame(cls, value: int) -> int:
        if value < 10 or value > 100:
            raise ValueError("detector_frame_ms must be between 10 and 100")
        return value

    @field_validator("buffer_seconds")
    @classmethod
    def _buffer_seconds(cls, value: float) -> float:
        if value <= 0 or value > 5.0:
            raise ValueError("buffer_seconds must be between 0 and 5")
        return value

    @field_validator("num_threads")
    @classmethod
    def _num_threads(cls, value: int) -> int:
        if value < 1 or value > 4:
            raise ValueError("num_threads must be between 1 and 4")
        return value

    @field_validator("num_trailing_blanks")
    @classmethod
    def _trailing_blanks(cls, value: int) -> int:
        if value < 0 or value > 16:
            raise ValueError("num_trailing_blanks must be between 0 and 16")
        return value

    @field_validator("eval_trailing_silence_ms")
    @classmethod
    def _eval_trailing_silence(cls, value: int) -> int:
        if value < 0 or value > 3000:
            raise ValueError("eval_trailing_silence_ms must be between 0 and 3000")
        return value


class VadConfig(BaseModel):
    provider: ProviderName = "energy"
    silence_seconds: float = 0.8
    min_speech_seconds: float = 0.25
    energy_threshold: float = 400.0
    frame_ms: int = 30


class MonitoringConfig(BaseModel):
    prometheus_url: str = "http://bertha.gamehendge:9090"
    timeout_seconds: float = 5.0
    stale_after_seconds: float = 120.0
    enabled: bool = True


class PrivacyConfig(BaseModel):
    retain_audio: bool = False
    retain_transcripts: bool = False
    retain_conversations: bool = False
    diagnostic_audio_dir: str | None = None


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8080
    lan_exposure: bool = False
    admin_token: str | None = None
    admin_token_file: str | None = None
    read_token: str | None = None
    read_token_file: str | None = None
    max_request_bytes: int = 1_048_576
    rate_limit_per_minute: int = 60
    request_timeout_seconds: float = 30.0

    @model_validator(mode="after")
    def _lan_requires_explicit_bind(self) -> ServerConfig:
        if self.host not in {"127.0.0.1", "::1", "localhost"} and not self.lan_exposure:
            raise ValueError("non-localhost bind requires server.lan_exposure = true")
        return self


class RuntimeConfig(BaseModel):
    conversation_timeout_seconds: float = 45.0
    idle_listen: bool = True
    half_duplex: bool = True
    demo_mode: bool = False
    state_dir: str = "var/lib/mockingbird"
    ui_enabled: bool = True


class NotificationConfig(BaseModel):
    enabled: bool = True
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "07:00"
    timezone: str = "America/New_York"
    max_queue: int = 32
    dedupe_seconds: float = 60.0
    do_not_disturb: bool = False


class LoggingConfig(BaseModel):
    level: LogLevel = "INFO"
    json_logs: bool = True
    include_transcripts: bool = False


class ButterConfig(BaseModel):
    enabled: bool = False
    base_url: str | None = None
    timeout_seconds: float = 5.0


class LocationConfig(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    label: str | None = None


class WeatherConfig(BaseModel):
    enabled: bool = True
    provider: str = "open-meteo"
    timezone: str = "America/New_York"
    default_location: str = "home"
    cache_ttl_seconds: float = 900.0
    timeout_seconds: float = 8.0
    nws_user_agent: str = "Mockingbird/0.1 (household appliance)"
    locations: dict[str, LocationConfig] = Field(
        default_factory=lambda: {
            "home": LocationConfig(label="home"),
            "homestead": LocationConfig(label="homestead"),
            "farm": LocationConfig(label="farm"),
        }
    )


class PresentationConfig(BaseModel):
    profile: str = "household"
    return_home_seconds: float = 120.0
    appearance: str = "night"
    reduced_motion: bool = False
    text_scale: float = 1.0
    context_ttl_seconds: float = 300.0


class TodoistConfig(BaseModel):
    enabled: bool = False
    token: str | None = None
    token_file: str | None = None
    timeout_seconds: float = 8.0
    project_map: dict[str, str] = Field(default_factory=dict)


class CalendarConfig(BaseModel):
    provider: str = "local"
    timezone: str = "America/New_York"
    caldav_url: str | None = None
    username: str | None = None
    password_file: str | None = None
    allow_writes: bool = False
    timeout_seconds: float = 8.0


class EmailConfig(BaseModel):
    enabled: bool = False
    provider: str = "gmail"
    token_file: str | None = None
    timeout_seconds: float = 8.0


class SpotifyConfig(BaseModel):
    enabled: bool = False
    token_file: str | None = None
    timeout_seconds: float = 8.0


class YoutubeConfig(BaseModel):
    enabled: bool = False
    api_key_file: str | None = None
    timeout_seconds: float = 8.0


class HomeAssistantConfig(BaseModel):
    enabled: bool = False
    base_url: str | None = None
    token: str | None = None
    token_file: str | None = None
    timeout_seconds: float = 8.0
    entity_allowlist: list[str] = Field(default_factory=list)
    service_allowlist: list[str] = Field(default_factory=list)
    area_allowlist: list[str] = Field(default_factory=list)
    websocket_enabled: bool = True
    stale_after_seconds: float = 120.0


class ApplicationsConfig(BaseModel):
    registry_file: str | None = None


class CompanionConfig(BaseModel):
    enabled: bool = True
    session_ttl_seconds: float = 43200.0


class Settings(BaseSettings):
    """Root settings object."""

    model_config = SettingsConfigDict(
        env_prefix="MOCKINGBIRD_",
        env_nested_delimiter="__",
        extra="ignore",
        nested_model_default_partial_update=True,
    )

    device: DeviceConfig = Field(default_factory=DeviceConfig)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    stt: SttConfig = Field(default_factory=SttConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    tts: TtsConfig = Field(default_factory=TtsConfig)
    wakeword: WakeWordConfig = Field(default_factory=WakeWordConfig)
    vad: VadConfig = Field(default_factory=VadConfig)
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    notifications: NotificationConfig = Field(default_factory=NotificationConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    butter: ButterConfig = Field(default_factory=ButterConfig)
    weather: WeatherConfig = Field(default_factory=WeatherConfig)
    presentation: PresentationConfig = Field(default_factory=PresentationConfig)
    todoist: TodoistConfig = Field(default_factory=TodoistConfig)
    calendar: CalendarConfig = Field(default_factory=CalendarConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    spotify: SpotifyConfig = Field(default_factory=SpotifyConfig)
    youtube: YoutubeConfig = Field(default_factory=YoutubeConfig)
    homeassistant: HomeAssistantConfig = Field(default_factory=HomeAssistantConfig)
    companion: CompanionConfig = Field(default_factory=CompanionConfig)
    applications: ApplicationsConfig = Field(default_factory=ApplicationsConfig)
    config_path: str | None = None
    debug: bool = False

    def redacted_dict(self) -> dict[str, Any]:
        payload = self.model_dump()
        return redact_secrets(payload)


SECRET_KEYS = {
    "api_key",
    "admin_token",
    "read_token",
    "password",
    "secret",
    "token",
}


def redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if key.lower() in SECRET_KEYS or key.lower().endswith("_token"):
                redacted[key] = "***" if item else item
            else:
                redacted[key] = redact_secrets(item)
        return redacted
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def _read_secret_file(path: str | None) -> str | None:
    if not path:
        return None
    secret_path = Path(path)
    if not secret_path.is_file():
        raise ConfigurationError(f"secret file not found: {path}")
    return secret_path.read_text(encoding="utf-8").strip()


def _deep_merge(base: dict[str, Any], overlay: Mapping[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in overlay.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ConfigurationError(f"configuration file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigurationError(f"invalid TOML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationError(f"configuration root must be a table: {path}")
    return data


def _env_overrides(environ: Mapping[str, str]) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    prefix = "MOCKINGBIRD_"
    for key, raw in environ.items():
        if not key.startswith(prefix) or key in {"MOCKINGBIRD_CONFIG"}:
            continue
        path = key[len(prefix) :].lower().split("__")
        cursor: dict[str, Any] = overrides
        for part in path[:-1]:
            next_cursor = cursor.setdefault(part, {})
            if not isinstance(next_cursor, dict):
                raise ConfigurationError(f"conflicting environment override for {key}")
            cursor = next_cursor
        cursor[path[-1]] = _coerce_env_value(raw)
    return overrides


def _coerce_env_value(raw: str) -> Any:
    lowered = raw.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"none", "null"}:
        return None
    try:
        if raw.isdigit() or (raw.startswith("-") and raw[1:].isdigit()):
            return int(raw)
        return float(raw)
    except ValueError:
        return raw


def default_config_candidates() -> list[Path]:
    env_path = os.environ.get("MOCKINGBIRD_CONFIG")
    candidates: list[Path] = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend(
        [
            Path("config/mockingbird.toml"),
            Path("/etc/mockingbird/mockingbird.toml"),
        ]
    )
    return candidates


def resolve_config_path(explicit: str | Path | None = None) -> Path | None:
    if explicit:
        return Path(explicit)
    for candidate in default_config_candidates():
        if candidate.is_file():
            return candidate
    return None


def load_settings(
    *,
    config_path: str | Path | None = None,
    cli_overrides: Mapping[str, Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Load settings using the documented precedence order."""

    env = environ if environ is not None else os.environ
    data: dict[str, Any] = {}
    resolved = resolve_config_path(config_path)
    if resolved is not None:
        data = _deep_merge(data, _load_toml(resolved))
        data["config_path"] = str(resolved)
    data = _deep_merge(data, _env_overrides(env))
    if cli_overrides:
        data = _deep_merge(data, dict(cli_overrides))
    try:
        settings = Settings.model_validate(data)
    except Exception as exc:  # pydantic.ValidationError
        raise ConfigurationError(str(exc)) from exc
    _apply_secret_files(settings)
    return settings


def _apply_secret_files(settings: Settings) -> None:
    if settings.stt.api_key is None:
        settings.stt.api_key = _read_secret_file(settings.stt.api_key_file)
    if settings.llm.api_key is None:
        settings.llm.api_key = _read_secret_file(settings.llm.api_key_file)
    if settings.tts.api_key is None:
        settings.tts.api_key = _read_secret_file(settings.tts.api_key_file)
    if settings.server.admin_token is None:
        settings.server.admin_token = _read_secret_file(settings.server.admin_token_file)
    if settings.server.read_token is None:
        settings.server.read_token = _read_secret_file(settings.server.read_token_file)
    if settings.todoist.token is None:
        settings.todoist.token = _read_secret_file(settings.todoist.token_file)
    if settings.homeassistant.token is None and settings.homeassistant.token_file:
        settings.homeassistant.token = _read_secret_file(settings.homeassistant.token_file)


def mock_settings() -> Settings:
    """Return a complete in-memory configuration that needs no hardware or network."""

    return Settings(
        audio=AudioConfig(backend="mock"),
        stt=SttConfig(provider="mock"),
        llm=LlmConfig(provider="mock"),
        tts=TtsConfig(provider="mock"),
        wakeword=WakeWordConfig(provider="disabled"),
        vad=VadConfig(provider="energy"),
        runtime=RuntimeConfig(
            demo_mode=True,
            state_dir=os.environ.get("MOCKINGBIRD_TEST_STATE_DIR", "var/lib/mockingbird-test"),
        ),
        monitoring=MonitoringConfig(enabled=False),
        weather=WeatherConfig(enabled=True),
    )
