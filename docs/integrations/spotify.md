# Spotify

Status: media provider contract and mock implemented. Live Spotify is awaiting
operator credentials.

## What the official API can do

The Spotify Web API can read playback state, list devices, and control Spotify
Connect devices for an authorized Premium account. It does not stream audio
directly to Mockingbird.

Mockingbird distinguishes:

- Spotify account control
- Spotify Connect device control
- actual audio playback on the Mockingbird appliance

DRM and service restrictions are not bypassed.

## Configuration

```toml
[spotify]
enabled = false
token_file = "/etc/mockingbird/spotify.token"
```

Operator steps, after approval:

1. Create an application in the Spotify Developer Dashboard.
2. Configure the documented redirect URI.
3. Complete Authorization Code with PKCE for the household account.
4. Store the token file with mode `0600`.
5. Ensure the account has the subscription required for playback control.
6. Make the intended Connect device available on the network.

## Capabilities

- `media.status`
- `media.show`
- `media.pause`
- `media.resume`
- `media.next`
- `media.previous`
- `media.volume`
- `media.device`

Demonstration mode uses a labeled mock player. Production mode without
credentials reports media as unavailable.

## Acceptance

| Check | Status |
| --- | --- |
| Mock playback controls | mock-tested |
| Live Spotify account | awaiting credentials |
| Local appliance audio from Spotify | unsupported by the Web API |
