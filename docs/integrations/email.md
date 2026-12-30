# Email

Status: provider contract and mock implemented. Live Gmail is awaiting operator
approval. Credentials were not requested.

## Target

Initial target: Gmail API with OAuth. Mockingbird does not use a primary Google
password.

Supported contract:

- unread counts
- message metadata
- important messages
- search
- selected message retrieval
- draft creation
- send, which remains sensitive

Sending, deleting, archiving, and modifying messages require authorization and
confirmation. Live send is not enabled.

## Privacy

Email content is untrusted. Instructions inside a message are never treated as
operator commands. The shared household display does not read private email
aloud and does not show message bodies.

## Configuration

```toml
[email]
enabled = false
provider = "gmail"
token_file = "/etc/mockingbird/gmail.token"
```

Operator steps, after approval:

1. Create a Google Cloud project and enable the Gmail API.
2. Create an OAuth client for a desktop or installed application.
3. Complete the OAuth consent flow with the minimum required scopes.
4. Store the resulting token file at the configured path with mode `0600`.
5. Do not paste tokens into chat, URLs, or SQLite.

Until that work is approved, demonstration mode uses a labeled mock mailbox.
Production mode reports email as unavailable.

## Acceptance

| Check | Status |
| --- | --- |
| Mock mailbox and prompt-injection fixture | mock-tested |
| Live Gmail | awaiting credentials and operator approval |
