"""BUTTER observation contract.

This module does not invent BUTTER endpoints. Until an independently verified
API is documented, Mockingbird uses a mock observer and refuses execution.
"""

from __future__ import annotations

from dataclasses import dataclass

from mockingbird.config import ButterConfig
from mockingbird.errors import AuthorizationError, ProviderUnavailableError


@dataclass(frozen=True, slots=True)
class ButterObservation:
    available: bool
    summary: str
    errands: tuple[str, ...] = ()


class ButterClient:
    def __init__(self, config: ButterConfig) -> None:
        self.config = config

    async def observe(self) -> ButterObservation:
        if not self.config.enabled or not self.config.base_url:
            return ButterObservation(
                available=False,
                summary="BUTTER interface is not configured. Observations are unavailable.",
            )
        raise ProviderUnavailableError(
            "BUTTER HTTP contract has not been independently verified; refusing to guess endpoints",
            provider="butter",
        )

    async def execute(self, action: str) -> None:
        raise AuthorizationError(
            "Mockingbird cannot execute BUTTER actions; authorization is independently enforced"
        )


class MockButterClient:
    async def observe(self) -> ButterObservation:
        return ButterObservation(
            available=False,
            summary="BUTTER is unavailable in mock mode.",
            errands=(),
        )

    async def execute(self, action: str) -> None:
        raise AuthorizationError("mock BUTTER refuses execution")
