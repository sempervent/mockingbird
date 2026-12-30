# ADR 0006: Runtime state machine

## Status

Accepted

## Context

A voice appliance needs observable, bounded behavior.

## Decision

The runtime uses an explicit asynchronous state machine with tested allowed
transitions. One conversation is active at a time. Queues and timeouts are
bounded. SIGINT and SIGTERM stop the appliance cleanly.

## Consequences

Illegal transitions fail loudly in tests. The UI and metrics can display the
current state without inspecting provider internals.
