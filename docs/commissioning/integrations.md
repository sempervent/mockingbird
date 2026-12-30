# Integration commissioning

Connect external accounts only with operator approval. Do not invent
authentication procedures. Do not obtain credentials without approval.

## Status legend

- implemented
- mock-tested
- contract-tested
- live-tested
- awaiting credentials
- unsupported
- planned

## Weather

1. Obtain latitude and longitude from the operator. Do not invent them.
2. Add the coordinates under `[weather.locations.home]`, `homestead`, and
   `farm`.
3. Restart Mockingbird.
4. Ask `What is the weather today?` and confirm the display shows live or
   cached data, not simulated data.

Current status: implemented, contract-tested, awaiting coordinates.

## Todoist

Follow [../integrations/todoist.md](../integrations/todoist.md). Current status:
implemented, mock-tested, contract-tested, awaiting credentials.

## Calendar

Follow [../integrations/calendar.md](../integrations/calendar.md). Current
status: local calendar mock-tested; CalDAV contract-tested; live accounts
awaiting credentials. Do not modify live events during development.

## Email, Spotify, YouTube, Home Assistant

Follow the matching integration documents. Current status: contracts and mocks
implemented; live accounts awaiting credentials.

## iPhone Shortcuts

Follow [../integrations/iphone.md](../integrations/iphone.md). Enable LAN
exposure only with tokens. Current status: companion interface implemented;
Shortcut installation awaiting operator setup.

## Gamehendge

Read-only Prometheus monitoring remains in place. Do not invent a BUTTER API
and do not enable arbitrary infrastructure execution.
