"""Structured logging with secret and transcript redaction."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from mockingbird.config import SECRET_KEYS, LoggingConfig

LOGGER_NAME = "mockingbird"


class StructuredFormatter(logging.Formatter):
    def __init__(self, *, json_logs: bool, include_transcripts: bool) -> None:
        super().__init__()
        self.json_logs = json_logs
        self.include_transcripts = include_transcripts

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "component": getattr(record, "component", record.name),
            "event": getattr(record, "event", record.getMessage()),
            "correlation_id": getattr(record, "correlation_id", None),
            "duration_ms": getattr(record, "duration_ms", None),
            "provider": getattr(record, "provider", None),
            "outcome": getattr(record, "outcome", None),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            payload.update(_sanitize_fields(extra, self.include_transcripts))
        if record.exc_info:
            payload["error"] = self.formatException(record.exc_info)
        if self.json_logs:
            return json.dumps(payload, default=str, separators=(",", ":"))
        parts = [
            payload["timestamp"],
            payload["severity"],
            str(payload["component"]),
            str(payload["event"]),
        ]
        if payload["correlation_id"]:
            parts.append(f"cid={payload['correlation_id']}")
        if payload["provider"]:
            parts.append(f"provider={payload['provider']}")
        if payload["outcome"]:
            parts.append(f"outcome={payload['outcome']}")
        return " ".join(parts)


def _sanitize_fields(fields: dict[str, Any], include_transcripts: bool) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in fields.items():
        lowered = key.lower()
        if lowered in SECRET_KEYS or lowered.endswith("_token") or "secret" in lowered:
            cleaned[key] = "***"
            continue
        if not include_transcripts and lowered in {
            "transcript",
            "prompt",
            "response",
            "audio",
            "utterance",
        }:
            cleaned[key] = "[redacted]"
            continue
        cleaned[key] = value
    return cleaned


def setup_logging(config: LoggingConfig | None = None) -> logging.Logger:
    cfg = config or LoggingConfig()
    logger = logging.getLogger(LOGGER_NAME)
    logger.handlers.clear()
    logger.setLevel(cfg.level)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        StructuredFormatter(json_logs=cfg.json_logs, include_transcripts=cfg.include_transcripts)
    )
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def get_logger(component: str) -> logging.LoggerAdapter[logging.Logger]:
    return logging.LoggerAdapter(logging.getLogger(LOGGER_NAME), {"component": component})


def log_event(
    logger: logging.Logger | logging.LoggerAdapter[logging.Logger],
    event: str,
    *,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    logger.log(level, event, extra={"event": event, "fields": fields, **fields})
