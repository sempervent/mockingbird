"""Typed descriptors for integrations, capabilities, and action receipts."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4


class CapabilityCategory(StrEnum):
    READ = "READ"
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    COMPLETE = "COMPLETE"
    DELETE = "DELETE"
    CONTROL = "CONTROL"
    NAVIGATE = "NAVIGATE"
    ANNOUNCE = "ANNOUNCE"


class RiskLevel(StrEnum):
    LOW = "low"
    ROUTINE = "routine"
    SENSITIVE = "sensitive"


class ConfirmationPolicy(StrEnum):
    NONE = "none"
    VOICE = "voice"
    OPERATOR = "operator"


class DataFreshness(StrEnum):
    LIVE = "live"
    CACHED = "cached"
    SIMULATED = "simulated"
    UNAVAILABLE = "unavailable"
    STALE = "stale"
    LOADING = "loading"
    EMPTY = "empty"
    ERROR = "error"


class PrivacyClass(StrEnum):
    HOUSEHOLD = "household"
    PERSONAL = "personal"
    OPERATOR = "operator"
    ADMIN = "admin"


@dataclass(frozen=True, slots=True)
class ActionDescriptor:
    identifier: str
    integration: str
    title: str
    category: CapabilityCategory
    risk: RiskLevel
    confirmation: ConfirmationPolicy
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    permission: str
    idempotent: bool
    timeout_seconds: float
    display_behavior: str
    privacy: PrivacyClass = PrivacyClass.HOUSEHOLD

    def as_dict(self) -> dict[str, Any]:
        return {
            "identifier": self.identifier,
            "integration": self.integration,
            "title": self.title,
            "category": self.category.value,
            "risk": self.risk.value,
            "confirmation": self.confirmation.value,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "permission": self.permission,
            "idempotent": self.idempotent,
            "timeout_seconds": self.timeout_seconds,
            "display_behavior": self.display_behavior,
            "privacy": self.privacy.value,
        }


@dataclass(frozen=True, slots=True)
class IntegrationHealth:
    identifier: str
    available: bool
    authenticated: bool
    detail: str
    last_success_at: str | None = None
    freshness: DataFreshness = DataFreshness.UNAVAILABLE

    def as_dict(self) -> dict[str, Any]:
        return {
            "identifier": self.identifier,
            "available": self.available,
            "authenticated": self.authenticated,
            "detail": self.detail,
            "last_success_at": self.last_success_at,
            "freshness": self.freshness.value,
        }


@dataclass(frozen=True, slots=True)
class ActionRequest:
    capability: str
    arguments: dict[str, Any] = field(default_factory=dict)
    source: str = "voice"
    confirmed: bool = False
    operator_authenticated: bool = False
    correlation_id: str = field(default_factory=lambda: uuid4().hex[:12])


@dataclass(frozen=True, slots=True)
class ActionResult:
    ok: bool
    spoken: str
    data: dict[str, Any] = field(default_factory=dict)
    display_view: str | None = None
    freshness: DataFreshness = DataFreshness.LIVE
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "spoken": self.spoken,
            "data": self.data,
            "display_view": self.display_view,
            "freshness": self.freshness.value,
            "error": self.error,
        }


@dataclass(frozen=True, slots=True)
class ActionReceipt:
    action_id: str
    capability: str
    integration: str
    parameters: dict[str, Any]
    outcome: str
    confirmation_status: str
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "capability": self.capability,
            "integration": self.integration,
            "parameters": self.parameters,
            "outcome": self.outcome,
            "confirmation_status": self.confirmation_status,
            "created_at": self.created_at,
        }


SENSITIVE_PARAM_KEYS = {
    "password",
    "token",
    "secret",
    "authorization",
    "body",
    "content",
    "message",
    "email",
}


def sanitize_parameters(arguments: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in arguments.items():
        lowered = key.lower()
        if lowered in SENSITIVE_PARAM_KEYS or lowered.endswith("_token"):
            sanitized[key] = "***"
        elif isinstance(value, str) and len(value) > 120:
            sanitized[key] = value[:117] + "..."
        else:
            sanitized[key] = value
    return sanitized
