# ADR 0009: Data retention and household privacy

## Status

Accepted

## Context

The appliance has a microphone in a home.

## Decision

Audio, transcripts, and conversations are not retained by default. Wake-word
processing is local. Ambient audio is not continuously transmitted. Logs omit
secrets, raw audio, and transcripts by default. Diagnostic retention is an
explicit operator choice.

## Consequences

Debugging a missed utterance may require temporarily enabling retention.
Remote inference providers can still hear conversations the operator chooses
to send them.
