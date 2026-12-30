# ADR 0003: Native versus containerized deployment

## Status

Accepted

## Context

The Pi needs reliable ALSA access. Containers improve reproducibility on build
hosts such as Wilson.

## Decision

Native uv-managed systemd deployment is preferred for the first appliance
installation. Container images, Compose, and bake definitions are provided for
reproducible builds, with explicit device mounts and without privileged mode as
the default.

## Consequences

Operators must grant the native service account audio-group membership.
Container audio still requires host device access and is not claimed to be
simpler on this Pi.
