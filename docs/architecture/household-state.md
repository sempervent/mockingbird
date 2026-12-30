# Household state

Local household applications use SQLite. PostgreSQL and Redis are not required
for the baseline Raspberry Pi deployment.

## Database

Default path: `{runtime.state_dir}/household.sqlite`.

The store enables WAL mode, foreign keys, a busy timeout, and a process lock.
Schema versioning is recorded in `schema_migrations`. The current schema
version is `1`.

Stored data:

- shopping lists and items
- chores and completion history
- reminders
- notification history
- action receipts
- display preferences
- cache metadata
- local calendar events
- integration configuration references

Integration credentials are not stored in ordinary application tables. Use
secret files such as `todoist.token_file` and `calendar.password_file`.

## Local applications

Shopping, chores, reminders, notifications, and the demonstration calendar work
without external accounts or internet connectivity. They are replaceable
providers, not permanent competing sources of truth.

## Retention

Action receipts older than 90 days are deleted. Acknowledged notifications
older than 30 days are deleted. Raw microphone recordings are not stored.

## Backup and restore

Stop Mockingbird, then copy the SQLite file and its WAL sidecar if present:

```bash
sudo systemctl stop mockingbird
sudo cp /var/lib/mockingbird/household.sqlite /var/lib/mockingbird/household.sqlite.bak
```

Restore by stopping the service, replacing the database file, and starting the
service again. Do not copy a live WAL database without stopping the process.

## Concurrency

Dashboard rendering reads local SQLite state and cached provider results.
External refresh runs in a background task and does not block the home screen.
