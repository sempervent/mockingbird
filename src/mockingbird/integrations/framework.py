"""Shared helpers for typed household integrations."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from mockingbird.capabilities.models import (
    ActionDescriptor,
    CapabilityCategory,
    ConfirmationPolicy,
    DataFreshness,
    IntegrationHealth,
    PrivacyClass,
    RiskLevel,
)


def descriptor(
    identifier: str,
    integration: str,
    title: str,
    category: CapabilityCategory,
    *,
    risk: RiskLevel = RiskLevel.LOW,
    confirmation: ConfirmationPolicy = ConfirmationPolicy.NONE,
    properties: dict[str, Any] | None = None,
    required: list[str] | None = None,
    permission: str = "household.read",
    idempotent: bool = True,
    timeout_seconds: float = 8.0,
    display_behavior: str = "update",
    privacy: PrivacyClass = PrivacyClass.HOUSEHOLD,
) -> ActionDescriptor:
    return ActionDescriptor(
        identifier=identifier,
        integration=integration,
        title=title,
        category=category,
        risk=risk,
        confirmation=confirmation,
        input_schema={
            "type": "object",
            "properties": properties or {},
            "required": required or [],
        },
        output_schema={"type": "object"},
        permission=permission,
        idempotent=idempotent,
        timeout_seconds=timeout_seconds,
        display_behavior=display_behavior,
        privacy=privacy,
    )


def health(
    identifier: str,
    *,
    available: bool,
    authenticated: bool,
    detail: str,
    last_success_at: str | None = None,
    freshness: DataFreshness = DataFreshness.UNAVAILABLE,
) -> IntegrationHealth:
    return IntegrationHealth(
        identifier=identifier,
        available=available,
        authenticated=authenticated,
        detail=detail,
        last_success_at=last_success_at,
        freshness=freshness,
    )


def ok(
    spoken: str,
    data: dict[str, Any] | None = None,
    *,
    display_view: str | None = None,
    freshness: DataFreshness = DataFreshness.LIVE,
) -> dict[str, Any]:
    return {
        "ok": True,
        "spoken": spoken,
        "data": data or {},
        "display_view": display_view,
        "freshness": freshness.value,
    }


def fail(
    spoken: str,
    *,
    error: str | None = None,
    freshness: DataFreshness = DataFreshness.ERROR,
    display_view: str | None = None,
) -> dict[str, Any]:
    return {
        "ok": False,
        "spoken": spoken,
        "data": {},
        "display_view": display_view,
        "freshness": freshness.value,
        "error": error or spoken,
    }


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


STRING = {"type": "string"}
NUMBER = {"type": "number"}
BOOLEAN = {"type": "boolean"}
