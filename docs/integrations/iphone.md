# iPhone and Apple ecosystem

Status: authenticated mobile-responsive companion interface and Shortcut-
compatible REST API implemented. Native iOS application: not in this operation.

## Companion interface

Open `http://127.0.0.1:8080/companion` on the appliance, or through an
operator-controlled LAN bind. The companion can:

- send a household request
- show the shopping list
- show the agenda
- switch the Mockingbird display

Browser clients authenticate with a same-origin session cookie and CSRF token.
Companion clients may use a bearer token. Do not put tokens in URLs. Do not
expose the companion API publicly.

## Apple Shortcuts

Shortcuts can call the local API with a bearer token.

Add a shopping item:

```http
POST /api/v1/intent
Authorization: Bearer <admin-token>
Content-Type: application/json

{"text": "Add coffee to the Costco shopping list."}
```

Create a reminder:

```http
POST /api/v1/actions
Authorization: Bearer <admin-token>
Content-Type: application/json

{"capability": "reminders.create", "arguments": {"title": "Check the generator", "due_at": "2026-12-31T14:00:00+00:00"}}
```

Retrieve the shopping list:

```http
GET /api/v1/shopping
Authorization: Bearer <read-token>
```

Retrieve the agenda:

```http
GET /api/v1/agenda
Authorization: Bearer <read-token>
```

Control the display:

```http
POST /api/v1/presentation
Authorization: Bearer <admin-token>
Content-Type: application/json

{"view": "HOME"}
```

These examples assume LAN exposure is explicitly enabled and tokens are
configured. Default binding remains localhost.

## Evaluated Apple paths

| Approach | Status |
| --- | --- |
| Mobile web companion | implemented |
| Authenticated REST API | implemented |
| Siri Shortcuts via HTTP | documented, awaiting operator Shortcut setup |
| iCloud Calendar via CalDAV | documented, awaiting app-specific password |
| Apple Reminders native Linux API | unsupported; no verified native Linux API |
| iPhone-side Reminders bridge | planned |
| iPhone notifications | planned |
| Focus mode synchronization | unsupported in this operation |
| Home Assistant companion | planned through the Home Assistant integration |

Linux does not have a verified native Apple Reminders API. Mockingbird does not
claim one.
