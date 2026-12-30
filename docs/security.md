# Security and privacy

## Baseline

- Localhost binding by default
- Explicit configuration for LAN exposure
- Authentication for administrative endpoints when exposed
- Read authentication for status, history, and server-sent events when LAN
  exposure is enabled
- Separate read-only and privileged interfaces
- Request size limits and rate limits
- Bounded timeouts
- Secret redaction
- No shell interpolation of user or model input
- Explicit subprocess argument arrays
- No arbitrary remote execution
- Least-privilege systemd configuration

## Untrusted inputs

Treat these as untrusted:

- speech transcriptions
- language-model responses
- remote notifications
- external documents
- provider metadata
- tool-call proposals

A wake word or spoken "yes" is not sufficient authorization for a sensitive
action.

## Browser sessions

Browser clients use a same-origin `mb_session` cookie. Mutating browser
requests require `X-CSRF-Token`. Bearer authentication remains available for
authorized companion clients. Tokens are not accepted in URLs.

## Household privacy

Mockingbird listens in a home. By default it does not retain audio,
transcripts, or conversations, and it does not continuously transmit ambient
audio.

A remotely accessible voice appliance may expose conversations to its
configured inference providers. Keep those providers on the Gamehendge network
unless the operator deliberately chooses otherwise.

The microphone can be muted explicitly. The display shows mute and listening
state.

Mockingbird does not implement persistent behavioral surveillance.

## Notifications

There is no public unauthenticated speech endpoint. Publishing notifications
requires the administrative interface.
