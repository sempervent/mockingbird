"""Discoverable registry of integrations and capabilities."""

from __future__ import annotations

from typing import Any, Protocol

from mockingbird.capabilities.models import ActionDescriptor, IntegrationHealth
from mockingbird.errors import MockingbirdError


class Integration(Protocol):
    identifier: str
    display_name: str
    provider_type: str

    def configuration_schema(self) -> dict[str, Any]: ...

    def capabilities(self) -> list[ActionDescriptor]: ...

    def widgets(self) -> list[str]: ...

    def cache_policy(self) -> dict[str, Any]: ...

    async def health(self) -> IntegrationHealth: ...

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class CapabilityRegistry:
    def __init__(self) -> None:
        self._integrations: dict[str, Integration] = {}
        self._capabilities: dict[str, ActionDescriptor] = {}

    def register(self, integration: Integration) -> None:
        if integration.identifier in self._integrations:
            raise MockingbirdError(f"integration already registered: {integration.identifier}")
        self._integrations[integration.identifier] = integration
        for descriptor in integration.capabilities():
            if descriptor.identifier in self._capabilities:
                raise MockingbirdError(f"capability already registered: {descriptor.identifier}")
            if descriptor.integration != integration.identifier:
                raise MockingbirdError(
                    "capability "
                    f"{descriptor.identifier} does not belong to {integration.identifier}"
                )
            self._capabilities[descriptor.identifier] = descriptor

    def integration(self, identifier: str) -> Integration:
        try:
            return self._integrations[identifier]
        except KeyError as exc:
            raise MockingbirdError(f"unknown integration: {identifier}") from exc

    def capability(self, identifier: str) -> ActionDescriptor:
        try:
            return self._capabilities[identifier]
        except KeyError as exc:
            raise MockingbirdError(f"unknown capability: {identifier}") from exc

    def has_capability(self, identifier: str) -> bool:
        return identifier in self._capabilities

    def list_integrations(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for integration in self._integrations.values():
            items.append(
                {
                    "identifier": integration.identifier,
                    "display_name": integration.display_name,
                    "provider_type": integration.provider_type,
                    "configuration_schema": integration.configuration_schema(),
                    "capabilities": [item.identifier for item in integration.capabilities()],
                    "widgets": integration.widgets(),
                    "cache_policy": integration.cache_policy(),
                }
            )
        return items

    def list_capabilities(self) -> list[dict[str, Any]]:
        return [descriptor.as_dict() for descriptor in self._capabilities.values()]

    async def health(self) -> list[dict[str, Any]]:
        reports: list[dict[str, Any]] = []
        for integration in self._integrations.values():
            reports.append((await integration.health()).as_dict())
        return reports

    def identifiers(self) -> list[str]:
        return list(self._integrations)
