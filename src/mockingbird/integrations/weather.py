"""Weather provider using Open-Meteo forecasts and NWS alerts."""

from __future__ import annotations

from typing import Any

import httpx

from mockingbird.cache.store import CacheService
from mockingbird.capabilities.models import CapabilityCategory, DataFreshness
from mockingbird.config import WeatherConfig
from mockingbird.integrations.framework import STRING, descriptor, fail, health, now_iso, ok

WMO_CONDITIONS = {
    0: "clear",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "rime fog",
    51: "light drizzle",
    61: "rain",
    63: "rain",
    65: "heavy rain",
    71: "snow",
    80: "rain showers",
    95: "thunderstorm",
}

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"


class WeatherIntegration:
    identifier = "weather"
    display_name = "Weather"
    provider_type = "open-meteo+nws"

    def __init__(
        self,
        config: WeatherConfig,
        cache: CacheService,
        *,
        client: httpx.AsyncClient | None = None,
        demo_mode: bool = False,
    ) -> None:
        self.config = config
        self.cache = cache
        self.demo_mode = demo_mode
        self._client = client
        self._owns_client = client is None
        self.selected = config.default_location
        self.last_success_at: str | None = None

    def configuration_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "locations": {"type": "object"},
                "default_location": {"type": "string"},
            },
        }

    def capabilities(self) -> list:
        return [
            descriptor(
                "weather.current",
                self.identifier,
                "Current weather",
                CapabilityCategory.READ,
                properties={"location": STRING},
            ),
            descriptor(
                "weather.forecast",
                self.identifier,
                "Weather forecast",
                CapabilityCategory.READ,
                properties={"location": STRING, "period": STRING},
            ),
            descriptor(
                "weather.alerts",
                self.identifier,
                "Weather alerts",
                CapabilityCategory.READ,
                properties={"location": STRING},
            ),
            descriptor(
                "weather.select_location",
                self.identifier,
                "Select weather location",
                CapabilityCategory.NAVIGATE,
                properties={"location": STRING},
                required=["location"],
            ),
            descriptor(
                "weather.show",
                self.identifier,
                "Show weather",
                CapabilityCategory.NAVIGATE,
                properties={"location": STRING, "period": STRING},
                display_behavior="navigate",
            ),
        ]

    def widgets(self) -> list[str]:
        return ["weather"]

    def cache_policy(self) -> dict[str, Any]:
        return {
            "ttl_seconds": self.config.cache_ttl_seconds,
            "timeout_seconds": self.config.timeout_seconds,
        }

    async def health(self):
        configured = self._configured_locations()
        if self.demo_mode:
            return health(
                self.identifier,
                available=True,
                authenticated=True,
                detail="simulated weather for demonstration",
                last_success_at=self.last_success_at,
                freshness=DataFreshness.SIMULATED,
            )
        if not configured:
            return health(
                self.identifier,
                available=False,
                authenticated=True,
                detail="weather coordinates are not configured",
                freshness=DataFreshness.UNAVAILABLE,
            )
        return health(
            self.identifier,
            available=True,
            authenticated=True,
            detail="Open-Meteo forecast and NWS alerts",
            last_success_at=self.last_success_at,
            freshness=DataFreshness.LIVE if self.last_success_at else DataFreshness.CACHED,
        )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        location = str(arguments.get("location") or self.selected)
        if capability == "weather.select_location":
            if location not in self.config.locations and location not in {
                "home",
                "homestead",
                "farm",
            }:
                return fail(f"Unknown location {location}.")
            self.selected = location
            return ok(
                f"Weather location is {location}.", {"location": location}, display_view="WEATHER"
            )
        if capability == "weather.show":
            self.selected = location
            snapshot = await self.snapshot(location, period=str(arguments.get("period") or "daily"))
            return self._spoken_snapshot(snapshot, show=True)
        if capability == "weather.current":
            return self._spoken_snapshot(await self.snapshot(location), show=False)
        if capability == "weather.forecast":
            period = str(arguments.get("period") or "daily")
            return self._spoken_snapshot(await self.snapshot(location, period=period), show=True)
        if capability == "weather.alerts":
            snapshot = await self.snapshot(location)
            alerts = snapshot.get("alerts") or []
            if snapshot.get("freshness") == "unavailable":
                return fail("Weather alerts are unavailable.", freshness=DataFreshness.UNAVAILABLE)
            if not alerts:
                return ok(
                    "There are no weather alerts.",
                    snapshot,
                    display_view="WEATHER",
                    freshness=DataFreshness(snapshot.get("freshness", "live")),
                )
            titles = ", ".join(
                str(item.get("event") or item.get("headline")) for item in alerts[:3]
            )
            return ok(f"Weather alerts: {titles}.", snapshot, display_view="WEATHER")
        return fail(f"Unsupported weather capability {capability}.")

    async def snapshot(
        self, location: str | None = None, *, period: str = "daily"
    ) -> dict[str, Any]:
        name = location or self.selected
        if self.demo_mode:
            payload = simulated_weather(name)
            self.last_success_at = now_iso()
            return payload
        coords = self.config.locations.get(name)
        if not coords or coords.latitude is None or coords.longitude is None:
            return {
                "location": name,
                "freshness": "unavailable",
                "detail": "coordinates are not configured",
                "alerts": [],
            }
        latitude = float(coords.latitude)
        longitude = float(coords.longitude)

        async def fetch() -> dict[str, Any]:
            return await self._fetch_live(name, latitude, longitude, period)

        cached = await self.cache.get_or_refresh(
            f"weather:{name}:{period}",
            fetch,
            provider=self.identifier,
            ttl_seconds=self.config.cache_ttl_seconds,
            timeout_seconds=self.config.timeout_seconds,
        )
        payload = dict(cached.get("payload") or {})
        payload["freshness"] = cached.get("freshness")
        payload["stale"] = cached.get("stale")
        payload["fetched_at"] = cached.get("fetched_at")
        if cached.get("error") and not payload.get("temperature"):
            payload["freshness"] = "unavailable"
            payload["detail"] = cached.get("error")
        elif payload.get("temperature") is not None:
            self.last_success_at = now_iso()
        return payload

    async def _fetch_live(
        self,
        name: str,
        latitude: float,
        longitude: float,
        period: str,
    ) -> dict[str, Any]:
        client = await self._http()
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,precipitation,weather_code,relative_humidity_2m",
            "hourly": "temperature_2m,precipitation_probability,weather_code",
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            ),
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": self.config.timezone,
            "forecast_days": 7,
        }
        response = await client.get(OPEN_METEO_URL, params=params)
        response.raise_for_status()
        forecast = response.json()
        alerts = await self._fetch_alerts(client, latitude, longitude)
        current = forecast.get("current") or {}
        daily = forecast.get("daily") or {}
        hourly = forecast.get("hourly") or {}
        code = int(current.get("weather_code") or 0)
        return {
            "location": name,
            "freshness": "live",
            "source": "open-meteo",
            "alert_source": "nws",
            "condition": WMO_CONDITIONS.get(code, "unknown"),
            "temperature": current.get("temperature_2m"),
            "precipitation_probability": (daily.get("precipitation_probability_max") or [None])[0],
            "high": (daily.get("temperature_2m_max") or [None])[0],
            "low": (daily.get("temperature_2m_min") or [None])[0],
            "daily": {
                "time": daily.get("time") or [],
                "high": daily.get("temperature_2m_max") or [],
                "low": daily.get("temperature_2m_min") or [],
                "precipitation_probability": daily.get("precipitation_probability_max") or [],
            },
            "hourly": {
                "time": (hourly.get("time") or [])[:24],
                "temperature": (hourly.get("temperature_2m") or [])[:24],
                "precipitation_probability": (hourly.get("precipitation_probability") or [])[:24],
            },
            "period": period,
            "alerts": alerts,
            "official_alerts": True,
        }

    async def _fetch_alerts(
        self,
        client: httpx.AsyncClient,
        latitude: float,
        longitude: float,
    ) -> list[dict[str, Any]]:
        try:
            response = await client.get(
                NWS_ALERTS_URL,
                params={"point": f"{latitude},{longitude}"},
                headers={
                    "User-Agent": self.config.nws_user_agent,
                    "Accept": "application/geo+json",
                },
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return []
        alerts: list[dict[str, Any]] = []
        for feature in payload.get("features") or []:
            props = feature.get("properties") or {}
            if props.get("status") not in {None, "Actual"}:
                continue
            alerts.append(
                {
                    "event": props.get("event"),
                    "headline": props.get("headline"),
                    "severity": props.get("severity"),
                    "expires": props.get("expires"),
                    "official": True,
                }
            )
        return alerts

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.config.timeout_seconds)
        return self._client

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    def _configured_locations(self) -> list[str]:
        names: list[str] = []
        for name, coords in self.config.locations.items():
            if coords.latitude is not None and coords.longitude is not None:
                names.append(name)
        return names

    def _spoken_snapshot(self, snapshot: dict[str, Any], *, show: bool) -> dict[str, Any]:
        freshness = DataFreshness(snapshot.get("freshness") or "unavailable")
        if freshness == DataFreshness.UNAVAILABLE or snapshot.get("temperature") is None:
            return fail(
                "Weather is unavailable until location coordinates are configured.",
                freshness=DataFreshness.UNAVAILABLE,
                display_view="WEATHER" if show else None,
            )
        prefix = "Simulated weather: " if freshness == DataFreshness.SIMULATED else ""
        stale = " Cached data is stale." if snapshot.get("stale") else ""
        spoken = (
            f"{prefix}{snapshot.get('location')} is {snapshot.get('condition')} "
            f"at {snapshot.get('temperature')} degrees, high {snapshot.get('high')}, "
            f"low {snapshot.get('low')}.{stale}"
        )
        return ok(spoken, snapshot, display_view="WEATHER" if show else None, freshness=freshness)


def simulated_weather(location: str) -> dict[str, Any]:
    return {
        "location": location,
        "freshness": "simulated",
        "source": "simulated",
        "alert_source": "simulated",
        "condition": "partly cloudy",
        "temperature": 68,
        "precipitation_probability": 20,
        "high": 74,
        "low": 55,
        "daily": {
            "time": ["today", "tomorrow"],
            "high": [74, 71],
            "low": [55, 52],
            "precipitation_probability": [20, 40],
        },
        "hourly": {"time": ["12:00"], "temperature": [68], "precipitation_probability": [10]},
        "alerts": [],
        "official_alerts": False,
        "detail": "simulated demonstration weather",
    }


def parse_open_meteo_fixture(payload: dict[str, Any], location: str) -> dict[str, Any]:
    current = payload.get("current") or {}
    daily = payload.get("daily") or {}
    code = int(current.get("weather_code") or 0)
    return {
        "location": location,
        "freshness": "live",
        "source": "open-meteo",
        "condition": WMO_CONDITIONS.get(code, "unknown"),
        "temperature": current.get("temperature_2m"),
        "precipitation_probability": (daily.get("precipitation_probability_max") or [None])[0],
        "high": (daily.get("temperature_2m_max") or [None])[0],
        "low": (daily.get("temperature_2m_min") or [None])[0],
        "alerts": [],
        "official_alerts": True,
    }
