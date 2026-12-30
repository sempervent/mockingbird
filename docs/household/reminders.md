# Reminders

Local reminders work without external accounts or internet connectivity.

## Data

Reminders may be one-time or recurring. Each reminder stores local timezone,
priority, optional notification delivery, snooze time, and acknowledgement
state.

## Capabilities

- `reminders.list`
- `reminders.create`
- `reminders.snooze`
- `reminders.dismiss`
- `reminders.show`

Dismissing a recurring reminder schedules the next occurrence. Dismissing a
one-time reminder acknowledges it.

## Voice examples

```text
Remind me tomorrow at nine to check the generator.
Show reminders.
```
