"""Validate, authorize, execute, and receipt household actions."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

from mockingbird.capabilities.models import (
    ActionReceipt,
    ActionRequest,
    ActionResult,
    DataFreshness,
    sanitize_parameters,
)
from mockingbird.capabilities.policy import ActionPolicy
from mockingbird.capabilities.registry import CapabilityRegistry
from mockingbird.errors import AuthorizationError, MockingbirdError, ProviderError
from mockingbird.household.store import HouseholdStore


class ActionExecutor:
    def __init__(
        self,
        registry: CapabilityRegistry,
        store: HouseholdStore,
        policy: ActionPolicy | None = None,
    ) -> None:
        self.registry = registry
        self.store = store
        self.policy = policy or ActionPolicy()
        self.pending: dict[str, ActionRequest] = {}

    async def execute(self, request: ActionRequest) -> tuple[ActionResult, ActionReceipt]:
        descriptor = self.registry.capability(request.capability)
        self._validate_arguments(descriptor.input_schema, request.arguments)
        confirmation_status = "none"
        try:
            confirmation_status = self.policy.authorize(descriptor, request)
        except AuthorizationError as exc:
            if "confirmation required" in str(exc):
                self.pending[request.correlation_id] = request
                result = ActionResult(
                    ok=False,
                    spoken="That action needs confirmation.",
                    error=str(exc),
                    data={"pending": request.correlation_id, "capability": request.capability},
                )
                receipt = self._receipt(
                    request, descriptor.integration, "pending_confirmation", "required"
                )
                await asyncio.to_thread(self.store.record_receipt, receipt)
                return result, receipt
            result = ActionResult(ok=False, spoken=str(exc), error=str(exc))
            receipt = self._receipt(request, descriptor.integration, "denied", "denied")
            await asyncio.to_thread(self.store.record_receipt, receipt)
            return result, receipt
        integration = self.registry.integration(descriptor.integration)
        try:
            payload = await asyncio.wait_for(
                integration.execute(descriptor.identifier, request.arguments),
                timeout=descriptor.timeout_seconds,
            )
        except TimeoutError:
            result = ActionResult(
                ok=False,
                spoken="That action timed out.",
                error="timeout",
                freshness=DataFreshness.ERROR,
            )
            receipt = self._receipt(request, descriptor.integration, "timeout", confirmation_status)
            await asyncio.to_thread(self.store.record_receipt, receipt)
            return result, receipt
        except (ProviderError, MockingbirdError, AuthorizationError) as exc:
            result = ActionResult(
                ok=False,
                spoken=str(exc),
                error=str(exc),
                freshness=DataFreshness.ERROR,
            )
            receipt = self._receipt(request, descriptor.integration, "error", confirmation_status)
            await asyncio.to_thread(self.store.record_receipt, receipt)
            return result, receipt
        ok = bool(payload.get("ok", True))
        if not ok:
            result = ActionResult(
                ok=False,
                spoken=str(payload.get("spoken") or "The action failed."),
                data=dict(payload.get("data") or {}),
                display_view=payload.get("display_view"),
                freshness=DataFreshness(payload.get("freshness", DataFreshness.ERROR.value)),
                error=str(payload.get("error") or "failed"),
            )
            receipt = self._receipt(request, descriptor.integration, "failed", confirmation_status)
            await asyncio.to_thread(self.store.record_receipt, receipt)
            return result, receipt
        result = ActionResult(
            ok=True,
            spoken=str(payload.get("spoken") or "Done."),
            data=dict(payload.get("data") or {}),
            display_view=payload.get("display_view"),
            freshness=DataFreshness(payload.get("freshness", DataFreshness.LIVE.value)),
        )
        receipt = self._receipt(request, descriptor.integration, "ok", confirmation_status)
        await asyncio.to_thread(self.store.record_receipt, receipt)
        return result, receipt

    def cancel_pending(self, correlation_id: str | None = None) -> bool:
        if correlation_id is None:
            if not self.pending:
                return False
            self.pending.clear()
            return True
        return self.pending.pop(correlation_id, None) is not None

    def _validate_arguments(self, schema: dict[str, Any], arguments: dict[str, Any]) -> None:
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        for name in required:
            if name not in arguments or arguments[name] in {None, ""}:
                raise MockingbirdError(f"missing argument: {name}")
        for name, value in arguments.items():
            if name not in properties:
                raise MockingbirdError(f"unexpected argument: {name}")
            expected = properties[name].get("type")
            if expected == "string" and not isinstance(value, str):
                raise MockingbirdError(f"argument {name} must be a string")
            if expected == "number" and not isinstance(value, int | float):
                raise MockingbirdError(f"argument {name} must be a number")
            if expected == "boolean" and not isinstance(value, bool):
                raise MockingbirdError(f"argument {name} must be a boolean")

    def _receipt(
        self,
        request: ActionRequest,
        integration: str,
        outcome: str,
        confirmation_status: str,
    ) -> ActionReceipt:
        return ActionReceipt(
            action_id=uuid4().hex[:12],
            capability=request.capability,
            integration=integration,
            parameters=sanitize_parameters(request.arguments),
            outcome=outcome,
            confirmation_status=confirmation_status,
        )
