# Home Assistant

Status: integration contract and mock entities implemented. Live Home Assistant
is awaiting operator configuration.

## Safety

Home Assistant uses an explicit entity and action allowlist. The language model
cannot execute arbitrary Home Assistant services. Locks and other security-
sensitive devices require an authenticated operator session.

## Configuration

```toml
[homeassistant]
enabled = true
base_url = "http://homeassistant.local:8123"
token_file = "/etc/mockingbird/homeassistant.token"
entity_allowlist = ["sensor.kitchen_temperature", "light.porch"]
service_allowlist = ["light.turn_on", "light.turn_off"]
```

Operator steps:

1. Create a long-lived access token in the Home Assistant profile.
2. Write the token to the configured file with mode `0600`.
3. Set the base URL reachable from Mockingbird.
4. List only the entities and services the household intends to expose.
5. Leave locks and alarm panels off the allowlist unless separately
   commissioned.

Until configuration exists, demonstration mode uses labeled mock entities.
Production mode reports Home Assistant as unavailable.

## Capabilities

- `hass.entities`
- `hass.state`
- `hass.light`
- `hass.lock`

## Acceptance

| Check | Status |
| --- | --- |
| Mock entities and allowlist | mock-tested |
| Live Home Assistant | awaiting credentials |
| Arbitrary service execution | unsupported |
