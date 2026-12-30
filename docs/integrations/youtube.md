# YouTube

Status: provider contract and mock implemented. Live YouTube Data API access is
awaiting operator credentials.

## Supported behavior

Where permitted, Mockingbird can search videos, keep a local display queue, and
request embedded playback. The display can move between the ambient dashboard
and a media view.

Mockingbird respects API quotas, authentication requirements, embedding
restrictions, playback policies, advertisements, and copyright. It does not
download videos or circumvent advertisements.

## Configuration

```toml
[youtube]
enabled = false
api_key_file = "/etc/mockingbird/youtube.key"
```

Operator steps, after approval:

1. Create a Google Cloud project and enable YouTube Data API v3.
2. Create an API key or OAuth client as required by the chosen calls.
3. Store the secret file with mode `0600`.
4. Keep quota use bounded; search is not performed on every dashboard refresh.

Embedded playback uses the official player interface. Some videos cannot be
embedded.

## Capabilities

- `youtube.search`
- `youtube.queue`
- `youtube.play`

## Acceptance

| Check | Status |
| --- | --- |
| Mock search and queue | mock-tested |
| Live YouTube API | awaiting credentials |
| Unauthorized download | unsupported |
