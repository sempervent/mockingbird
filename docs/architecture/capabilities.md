# Capability architecture

Mockingbird separates household control into typed layers:

1. Integration providers
2. Capability registry
3. Intent resolution
4. Action validation
5. Authorization and confirmation
6. Action execution
7. Information caching
8. Presentation state
9. Notification management
10. Conversational response generation

The language model may propose a structured capability and arguments. The
application validates the proposal, authorizes it, executes it, and records a
receipt. The model cannot invoke a shell, invent a network endpoint, or bypass
policy.

## Registry

Each integration exposes:

- identifier and display name
- provider type
- configuration schema
- capability descriptors
- health and authentication status
- cache policy
- widgets
- read and write capabilities

Capabilities are registered at startup. Adding a provider does not require
rewriting the conversational runtime.

Capability categories:

`READ`, `CREATE`, `UPDATE`, `COMPLETE`, `DELETE`, `CONTROL`, `NAVIGATE`,
`ANNOUNCE`.

Each action descriptor declares input and output schemas, permission category,
confirmation policy, idempotency, timeout, integration dependency, and display
behavior.

## Interaction pipeline

```text
spoken or typed request
  -> intent resolution
  -> capability selection
  -> typed argument validation
  -> authorization policy
  -> confirmation if necessary
  -> integration execution
  -> action receipt
  -> display update
  -> spoken response
```

Common commands such as `Go home.` are resolved deterministically and do not
require language-model inference.

## Risk and confirmation

| Risk | Examples | Confirmation |
| --- | --- | --- |
| Low | navigation, weather, calendar display, display preferences | none |
| Routine | shopping writes, ordinary chores, reminders | optional voice confirmation for selected calendar writes |
| Sensitive | email send, calendar cancellation, locks, infrastructure | authenticated operator session |

A spoken `yes` is not identity verification. Sensitive actions require an
authenticated operator session or another approved secondary mechanism.

Voice activation is not authentication.

## Receipts

Every executed action records:

- action identifier
- capability and integration
- sanitized parameters
- outcome
- timestamp
- confirmation status

Sensitive values such as tokens, message bodies, and email content are redacted.

## Failure semantics

A failed integration is never reported as a successful action. Demonstration
data is used only when `runtime.demo_mode` is enabled, and simulated results are
labeled.
