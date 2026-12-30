"""Allow-listed Prometheus queries."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from mockingbird.config import MonitoringConfig
from mockingbird.errors import ProviderError, ProviderTimeoutError, ProviderUnavailableError

ALLOWED_QUERIES = {
    "up_nodes": 'up{job="node-exporter"}',
    "up_host": 'up{job="node-exporter",host="%s"}',
    "memory_available": 'node_memory_MemAvailable_bytes{host="%s"}',
    "memory_total": 'node_memory_MemTotal_bytes{host="%s"}',
    "cpu_idle": 'avg(rate(node_cpu_seconds_total{mode="idle",host="%s"}[5m]))',
    "filesystem_avail": 'node_filesystem_avail_bytes{host="%s",fstype!~"tmpfs|overlay"}',
    "filesystem_size": 'node_filesystem_size_bytes{host="%s",fstype!~"tmpfs|overlay"}',
    "network_receive": 'sum(rate(node_network_receive_bytes_total{host="%s"}[5m]))',
    "zfs_pool_online": "gamehendge_zfs_pool_online",
    "zfs_pool_free": "gamehendge_zfs_pool_free_bytes",
    "zfs_pool_size": "gamehendge_zfs_pool_size_bytes",
    "qnap_volume_free": "gamehendge_qnap_volume_free_bytes",
    "qnap_volume_size": "gamehendge_qnap_volume_size_bytes",
    "qnap_volume_state": "gamehendge_qnap_volume_state",
    "smart_health": "gamehendge_smart_health_passed",
    "container_seen": "container_last_seen",
    "ha_backup_state": (
        'homeassistant_entity_available{entity="sensor.backup_backup_manager_state"}'
    ),
    "ha_backup_last": (
        'homeassistant_entity_available{entity="sensor.backup_last_successful_automatic_backup"}'
    ),
}


@dataclass(frozen=True, slots=True)
class QueryResult:
    query_name: str
    available: bool
    stale: bool
    samples: tuple[dict[str, Any], ...]
    detail: str


class PrometheusClient:
    def __init__(self, config: MonitoringConfig, client: httpx.AsyncClient | None = None) -> None:
        self.config = config
        self._client = client or httpx.AsyncClient(timeout=config.timeout_seconds)
        self._owns_client = client is None

    async def query(self, name: str, host: str | None = None) -> QueryResult:
        if name not in ALLOWED_QUERIES:
            raise ProviderError(f"query {name} is not allow-listed", provider="prometheus")
        template = ALLOWED_QUERIES[name]
        if "%s" in template:
            if not host or not host.replace("-", "").replace("_", "").isalnum():
                raise ProviderError(
                    "host label is required and must be a simple identifier", provider="prometheus"
                )
            expr = template % host
        else:
            expr = template
        url = f"{self.config.prometheus_url.rstrip('/')}/api/v1/query"
        try:
            response = await self._client.get(url, params={"query": expr})
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("prometheus timed out", provider="prometheus") from exc
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                "prometheus is unreachable", provider="prometheus"
            ) from exc
        if response.status_code >= 400:
            raise ProviderError(f"prometheus HTTP {response.status_code}", provider="prometheus")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(
                "prometheus returned malformed JSON", provider="prometheus"
            ) from exc
        if payload.get("status") != "success":
            return QueryResult(name, False, False, (), "prometheus query failed")
        results = payload.get("data", {}).get("result", [])
        samples: list[dict[str, Any]] = []
        stale = False
        now = time.time()
        for item in results:
            value = item.get("value") or [None, None]
            timestamp = float(value[0]) if value[0] is not None else 0.0
            if timestamp and (now - timestamp) > self.config.stale_after_seconds:
                stale = True
            samples.append(
                {
                    "metric": item.get("metric", {}),
                    "timestamp": timestamp,
                    "value": value[1],
                }
            )
        return QueryResult(name, True, stale, tuple(samples), f"{len(samples)} samples")

    async def alerts(self) -> QueryResult:
        url = f"{self.config.prometheus_url.rstrip('/')}/api/v1/alerts"
        try:
            response = await self._client.get(url)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("prometheus timed out", provider="prometheus") from exc
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                "prometheus is unreachable", provider="prometheus"
            ) from exc
        if response.status_code >= 400:
            raise ProviderError(f"prometheus HTTP {response.status_code}", provider="prometheus")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(
                "prometheus returned malformed JSON", provider="prometheus"
            ) from exc
        alerts = payload.get("data", {}).get("alerts", [])
        samples = tuple(
            {
                "metric": item.get("labels", {}),
                "timestamp": time.time(),
                "value": item.get("state"),
            }
            for item in alerts
        )
        return QueryResult("alerts", True, False, samples, f"{len(samples)} alerts")

    async def health(self) -> bool:
        try:
            response = await self._client.get(f"{self.config.prometheus_url.rstrip('/')}/-/ready")
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class MockPrometheusClient:
    def __init__(self) -> None:
        self.available = True

    async def query(self, name: str, host: str | None = None) -> QueryResult:
        if not self.available:
            return QueryResult(name, False, False, (), "mock prometheus unavailable")
        if name == "up_nodes":
            samples = (
                {"metric": {"host": "bertha"}, "timestamp": time.time(), "value": "1"},
                {"metric": {"host": "wilson"}, "timestamp": time.time(), "value": "0"},
                {"metric": {"host": "mockingbird"}, "timestamp": time.time(), "value": "1"},
            )
            return QueryResult(name, True, False, samples, "mock")
        if name == "up_host":
            value = "0" if host == "wilson" else "1"
            samples = (
                {"metric": {"host": host or "unknown"}, "timestamp": time.time(), "value": value},
            )
            return QueryResult(name, True, False, samples, "mock")
        if name == "zfs_pool_online":
            samples = (
                {
                    "metric": {"host": "mcgrupp", "pool": "icculus"},
                    "timestamp": time.time(),
                    "value": "1",
                },
            )
            return QueryResult(name, True, False, samples, "mock")
        if name == "zfs_pool_free":
            samples = (
                {
                    "metric": {"host": "mcgrupp", "pool": "icculus"},
                    "timestamp": time.time(),
                    "value": "1000",
                },
            )
            return QueryResult(name, True, False, samples, "mock")
        if name == "qnap_volume_free":
            samples = ({"metric": {"host": "tela"}, "timestamp": time.time(), "value": "2000"},)
            return QueryResult(name, True, False, samples, "mock")
        if name == "container_seen":
            samples = (
                {
                    "metric": {"host": "bertha", "name": "grafana"},
                    "timestamp": time.time(),
                    "value": "1",
                },
                {
                    "metric": {"host": "bertha", "name": "heimdall"},
                    "timestamp": time.time(),
                    "value": "1",
                },
            )
            return QueryResult(name, True, False, samples, "mock")
        if name in {"ha_backup_state", "ha_backup_last", "smart_health"}:
            samples = (
                {"metric": {"host": host or "mcgrupp"}, "timestamp": time.time(), "value": "1"},
            )
            return QueryResult(name, True, False, samples, "mock")
        samples = (
            {"metric": {"host": host or "bertha"}, "timestamp": time.time(), "value": "123"},
        )
        return QueryResult(name, True, False, samples, "mock")

    async def alerts(self) -> QueryResult:
        if not self.available:
            return QueryResult("alerts", False, False, (), "mock prometheus unavailable")
        return QueryResult("alerts", True, False, (), "mock")

    async def health(self) -> bool:
        return self.available

    async def aclose(self) -> None:
        return None
