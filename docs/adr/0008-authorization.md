# ADR 0008: Authorization boundaries

## Status

Accepted

## Context

Language-model output is untrusted. Gamehendge already has independently
enforced operational interfaces.

## Decision

Mockingbird never executes arbitrary commands because a model suggested them.
Prometheus access is limited to an allow-listed query set. BUTTER execution is
refused. No BUTTER endpoints are invented. Spoken "yes" is not authorization.

## Consequences

Infrastructure changes remain outside Mockingbird until a verified BUTTER
contract exists.
