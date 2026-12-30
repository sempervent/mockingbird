# ADR 0007: Notification handling

## Status

Accepted

## Context

A voice appliance should announce events without being asked, without creating
notification storms or treating announcements as user instructions.

## Decision

Notifications are schema-validated, deduplicated, expiring, and queued with
priorities. Quiet hours and do-not-disturb suppress non-urgent speech.
Announcements do not interrupt an active conversation unless marked urgent.
Publishing requires the administrative interface.

## Consequences

There is no public unauthenticated speech endpoint. Future authenticated
publishers can use the same schema.
