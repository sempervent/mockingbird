# Troubleshooting

## `doctor` reports STT unavailable

AUDITUS is not deployed yet. Either start the separate service or select
`stt.provider = "mock"` for local work. Mockingbird will not invent a
successful transcription.

## `doctor` reports LLM unavailable

Check `llm.base_url` and that the inference host is reachable by DNS name.
Ollama on `poster_nutbag.gamehendge:11434` is the current temporary server.

## No capture devices

```bash
arecord -l
uv run mockingbird devices
```

Confirm the service user is in the `audio` group and that
`audio.capture_device` uses a stable `CARD=` identifier.

## Playback silent

```bash
aplay -l
speaker-test -D plughw:CARD=vc4hdmi0,DEV=0 -c 2 -t wav
```

The HDMI monitor speakers are on `vc4hdmi0`.

## UI disconnected

The runtime does not depend on the browser. Restart Chromium or reload
`http://127.0.0.1:8080`. Check `/healthz` and `/readyz`.

## Configuration error on bind

A non-localhost host requires `server.lan_exposure = true`.

## Wake word never fires

The default wake-word provider is `disabled`. Use `mockingbird listen`, the
API listen endpoint, or enable a compatible provider. The phrase
"Mockingbird" is not a trained model.

## Tests fail in CI

Default tests must not need hardware or network services. Mark those tests
`hardware` or `external`.
