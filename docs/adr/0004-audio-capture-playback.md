# ADR 0004: Audio capture and playback

## Status

Accepted

## Context

The Pi already has ALSA utilities. PortAudio is useful but not required.

## Decision

The baseline audio path uses `arecord` and `aplay` through subprocess argument
arrays. Devices are selected by stable ALSA identifiers. Canonical audio is
16-bit, 16 kHz, mono PCM. `sounddevice` is an optional extra.

## Consequences

The baseline install stays small. Capture and playback depend on `alsa-utils`.
