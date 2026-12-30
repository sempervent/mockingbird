# ADR 0002: Provider abstractions

## Status

Accepted

## Context

Gamehendge inference engines, models, and hosts will change.

## Decision

STT, LLM, TTS, VAD, and wake-word providers implement small typed interfaces.
A registry builds the configured provider and optional fallback. Mock providers
are first-class so CI can run without hardware or network services.

## Consequences

New engines can be added without rewriting the runtime. Provider-specific
fields such as hidden reasoning are not required.
