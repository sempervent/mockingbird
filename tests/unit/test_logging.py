from __future__ import annotations

import json
import logging

from mockingbird.config import LoggingConfig
from mockingbird.logging import StructuredFormatter, log_event, setup_logging


def test_structured_formatter_redacts() -> None:
    formatter = StructuredFormatter(json_logs=True, include_transcripts=False)
    record = logging.LogRecord("mockingbird", logging.INFO, __file__, 1, "hello", (), None)
    record.event = "test"
    record.component = "unit"
    record.fields = {"api_key": "secret", "transcript": "private words", "provider": "mock"}
    payload = json.loads(formatter.format(record))
    assert payload["api_key"] == "***"
    assert payload["transcript"] == "[redacted]"
    assert payload["provider"] == "mock"


def test_plain_formatter() -> None:
    formatter = StructuredFormatter(json_logs=False, include_transcripts=True)
    record = logging.LogRecord("mockingbird", logging.INFO, __file__, 1, "hello", (), None)
    record.event = "boot"
    record.component = "runtime"
    text = formatter.format(record)
    assert "boot" in text


def test_setup_and_log_event() -> None:
    logger = setup_logging(LoggingConfig(json_logs=True, level="DEBUG"))
    log_event(logger, "unit_event", provider="mock", outcome="ok")
    assert logger.name == "mockingbird"
