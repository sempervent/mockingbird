# Weather

Status: implemented. Forecasts use Open-Meteo. Official alerts use the National
Weather Service. Household coordinates are awaiting operator configuration.
Live household locations have not been accepted.

## Why these providers

Open-Meteo provides current conditions, hourly forecast, and daily forecast
without an API key. The National Weather Service API provides official United
States alerts. Ordinary forecast information is never presented as an official
severe-weather warning.

## Configuration

Do not invent coordinates. Configure each saved location explicitly:

```toml
[weather]
enabled = true
provider = "open-meteo"
timezone = "America/New_York"
default_location = "home"
nws_user_agent = "Mockingbird/0.1 (household appliance)"

# [weather.locations.home]
# latitude = <operator-supplied>
# longitude = <operator-supplied>
# label = "home"
```

Leave coordinates unset until the operator supplies them. Until then,
production weather is unavailable rather than simulated.

Demonstration mode uses labeled simulated weather.

## Capabilities

- `weather.current`
- `weather.forecast`
- `weather.alerts`
- `weather.select_location`
- `weather.show`

Example phrases:

- What is the weather today?
- Will it rain at the farm this weekend?
- Show the hourly forecast.
- Are there any weather alerts?
- Show the weather at the farm.

## Caching and policy

Forecasts are cached. The dashboard reads the cache and does not issue a new
external request on every refresh. NWS requests send the configured User-Agent.

## Acceptance

| Check | Status |
| --- | --- |
| Open-Meteo parser and fixture | contract-tested |
| NWS alert parser with mocked HTTP | contract-tested |
| Demonstration weather | mock-tested |
| Live household coordinates | awaiting operator configuration |
