# ADR 0005: Wake-word selection

## Status

Superseded by [ADR 0011](0011-local-wakeword.md) for engine selection.
The default remains disabled.

## Context

openWakeWord's common packaging depends on `tflite-runtime`, which is not a
reliable baseline for Python 3.13 on ARM64 Debian 13. No custom Mockingbird
wake-word model exists.

## Decision

Wake-word detection stays local. The default provider is `disabled`, with CLI,
API, and push-to-talk fallbacks. An optional `pyopen-wakeword` extra may listen
for an existing supported phrase such as "hey jarvis". The energy provider is a
loudness trigger. It does not recognize a spoken phrase. The core application
remains on Python 3.13. The phrase "Mockingbird" is not claimed.

## Consequences

Hands-free wake requires an explicit provider choice and later measurement of
false wakes, latency, and speaker feedback.
