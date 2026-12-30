# Chores

Local chores work without external accounts or internet connectivity.

## Data

Chores may be one-time or recurring. Recurrence values are `daily`, `weekly`,
and `monthly`. Each chore may have a due date and optional assignee. Completion
history is retained. Overdue state is derived from the due date.

## Capabilities

- `chores.list`
- `chores.create`
- `chores.complete`
- `chores.assign`
- `chores.reschedule`
- `chores.show`

Completing a recurring chore records history and schedules the next due date.

## Voice examples

```text
What chores are outstanding?
Show chores.
```
