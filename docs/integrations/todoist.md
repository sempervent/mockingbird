# Todoist

Status: implemented against Todoist API v1. Mock-tested. Live account
acceptance is awaiting operator credentials.

Verified contract, 2026-12-30, from the official Todoist API v1 documentation:

- Base URL: `https://api.todoist.com/api/v1`
- Authentication: `Authorization: Bearer <token>`
- Personal API token or OAuth access token
- `GET /api/v1/projects`
- `GET /api/v1/tasks`
- `GET /api/v1/tasks/filter?query=today`
- `POST /api/v1/tasks`
- `POST /api/v1/tasks/{task_id}`
- `POST /api/v1/tasks/{task_id}/close`

REST API v2 is obsolete and is not used.

## Configuration

```toml
[todoist]
enabled = true
token_file = "/etc/mockingbird/todoist.token"

[todoist.project_map]
"household chores" = "PROJECT_ID"
"Costco shopping" = "PROJECT_ID"
"grocery shopping" = "PROJECT_ID"
"homestead maintenance" = "PROJECT_ID"
"farm maintenance" = "PROJECT_ID"
```

Create the token file with mode `0600`. Do not put the token in the TOML file
or in SQLite.

Operator steps:

1. Sign in to Todoist.
2. Open Settings → Integrations → Developer.
3. Copy the personal API token, or complete the documented OAuth flow for a
   registered Todoist application.
4. Write the token to `/etc/mockingbird/todoist.token`.
5. Set `todoist.enabled = true` and restart Mockingbird.

Mockingbird does not create projects automatically and does not import existing
tasks without approval.

## Capabilities

- `todoist.projects`
- `todoist.tasks`
- `todoist.create`
- `todoist.complete`
- `todoist.update`

When credentials are absent and demonstration mode is off, Todoist reports
unavailable. Demonstration mode uses a labeled mock provider.

## Acceptance

| Check | Status |
| --- | --- |
| API v1 contract | verified from official documentation |
| Mock provider | mock-tested |
| HTTP client with recorded responses | contract-tested |
| Live Todoist account | awaiting credentials |
