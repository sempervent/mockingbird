# Display commissioning

Physical display acceptance remains open until an attended operator session.

## Discovered hardware

On the development appliance the framebuffer reported `1920x1080`. Do not
assume touch capability. The layout supports `1920x1080`, `1280x720`, and other
reasonable landscape resolutions.

## Preview the ambient display

```bash
uv sync --locked
uv run mockingbird --config config/mockingbird.mock.toml serve
```

Open `http://127.0.0.1:8080` for the household dashboard and
`http://127.0.0.1:8080/companion` for the companion interface.

Text simulation without a microphone:

```bash
uv run mockingbird --config config/mockingbird.mock.toml intend "Show tomorrow's calendar"
curl -sS -X POST http://127.0.0.1:8080/api/v1/intent \
  -H 'Content-Type: application/json' \
  -d '{"text":"Show the shopping list."}'
```

## Eventual kiosk deployment

Chromium kiosk mode is the intended display path. Do not install a desktop
environment or enable kiosk services automatically. Do not install Chromium
merely to fabricate a browser benchmark.

Example attended command, after Chromium is already present:

```bash
chromium --kiosk --app=http://127.0.0.1:8080
```

## Acceptance

Software preview can verify layout, navigation, and structured widget states.
Physical HDMI appearance, viewing distance, and household usability remain
operator commissioning work.
