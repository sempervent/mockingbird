# Calendar

Status: local demonstration calendar implemented and mock-tested. CalDAV reader
implemented and contract-tested with a fixture. Live calendar accounts are
awaiting operator credentials. Live events were not modified during
development.

## Providers evaluated

| Path | Status |
| --- | --- |
| Local SQLite demonstration calendar | implemented, mock-tested |
| CalDAV | implemented reader, writes disabled by default |
| iCloud Calendar via CalDAV | supported path, awaiting app-specific password |
| Google Calendar | planned; OAuth not commissioned |

Mockingbird does not reverse-engineer private Apple APIs and does not request
or store a primary Apple Account password.

## Local calendar

The local calendar supports multiple calendars, timezone-aware events, all-day
events, recurrence, agenda, free/busy queries, creation, and cancellation.
Household views hide personal event details.

Capabilities:

- `calendar.agenda`
- `calendar.show`
- `calendar.create`
- `calendar.cancel`

`calendar.cancel` is sensitive and requires an authenticated operator session.

## CalDAV / iCloud

Use an app-specific password. Do not use the primary Apple Account password.

```toml
[calendar]
provider = "caldav"
timezone = "America/New_York"
caldav_url = "https://caldav.icloud.com/"
username = "apple-id@example.invalid"
password_file = "/etc/mockingbird/caldav.password"
allow_writes = false
```

Operator steps for iCloud:

1. Create an app-specific password in the Apple Account security settings.
2. Write that password to `/etc/mockingbird/caldav.password` with mode `0600`.
3. Set the CalDAV URL, username, and password file.
4. Leave `allow_writes = false` until the operator commissions writes.

Google Calendar requires a Google Cloud project, Calendar API enablement, and
OAuth client credentials. That live path is not commissioned.

## Acceptance

| Check | Status |
| --- | --- |
| Local calendar | mock-tested |
| CalDAV XML fixture | contract-tested |
| Live CalDAV account | awaiting credentials |
| Live event mutation | unsupported during development |
