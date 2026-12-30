"""Shared HTTP helpers with bounded timeouts and cancellation."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from mockingbird.cancel import CancelToken
from mockingbird.errors import (
    CancellationError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


async def request_json(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    provider: str,
    timeout_seconds: float,
    cancel: CancelToken | None = None,
    **kwargs: Any,
) -> Any:
    if cancel is not None:
        cancel.raise_if_cancelled()
    try:
        response = await asyncio.wait_for(
            client.request(method, url, **kwargs), timeout=timeout_seconds
        )
    except TimeoutError as exc:
        raise ProviderTimeoutError(
            f"{provider} timed out after {timeout_seconds:.1f}s", provider=provider
        ) from exc
    except httpx.TimeoutException as exc:
        raise ProviderTimeoutError(
            f"{provider} timed out after {timeout_seconds:.1f}s", provider=provider
        ) from exc
    except httpx.ConnectError as exc:
        raise ProviderUnavailableError(
            f"{provider} is unreachable: {exc}", provider=provider
        ) from exc
    except httpx.HTTPError as exc:
        raise ProviderError(
            f"{provider} HTTP error: {exc}", provider=provider, retryable=True
        ) from exc
    if cancel is not None and cancel.cancelled:
        raise CancellationError("provider request cancelled")
    if response.status_code >= 500:
        raise ProviderUnavailableError(
            f"{provider} returned HTTP {response.status_code}",
            provider=provider,
        )
    if response.status_code >= 400:
        raise ProviderError(
            f"{provider} returned HTTP {response.status_code}: {response.text[:200]}",
            provider=provider,
        )
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderError(f"{provider} returned malformed JSON", provider=provider) from exc


def auth_headers(api_key: str | None) -> dict[str, str]:
    if not api_key:
        return {}
    return {"Authorization": f"Bearer {api_key}"}
