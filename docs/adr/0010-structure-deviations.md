# ADR 0010: Repository structure deviations

## Status

Accepted

## Context

The mission proposed a directory tree and asked for an ADR when the tree is
adjusted.

## Decision

- Empty provider package `__init__` modules exist only where imports need them.
- `sounddevice` is optional rather than a baseline dependency.
- The UI is a FastAPI-served static instrument, not NiceGUI.
- Silero VAD is optional; energy VAD is the baseline.
- openWakeWord is optional through `pyopen-wakeword`.
- AUDITUS is documented as an external contract, not implemented here.
- `docs/auditus.md` was added because the service contract needed a home.
- No license file is present because licensing remains with the owner.

## Consequences

The repository stays installable on the Pi without heavy optional models.
