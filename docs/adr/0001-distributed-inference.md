# ADR 0001: Distributed inference

## Status

Accepted

## Context

Mockingbird is a Raspberry Pi 4 with 4 GB RAM. Speech recognition and language
inference belong on stronger Gamehendge hosts.

## Decision

Mockingbird remains the sensory and conversational interface. STT, LLM, and TTS
are remote or local providers selected by configuration. DNS names are used
instead of hardcoded addresses. Migrating inference hosts requires no source
change.

## Consequences

The appliance depends on network providers for real conversations. Provider
failure must degrade clearly rather than crash the process.
