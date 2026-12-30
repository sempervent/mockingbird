# Security

## Reporting

Report security issues privately to the repository owner. Do not file public
issues that include credentials, transcripts, or household audio.

## Baseline

- Localhost binding by default
- Explicit configuration required for LAN exposure
- Authentication for administrative endpoints
- Read authentication for status and event streams when LAN exposure is enabled
- Separate read-only and privileged interfaces
- Request size limits and bounded timeouts
- Secret redaction
- No shell interpolation of user or model input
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
action. Infrastructure-changing operations belong to independently enforced
interfaces such as BUTTER.

## Privacy

A remotely accessible voice appliance may expose conversations to its configured
inference providers. Keep providers on the Gamehendge network unless the
operator deliberately chooses otherwise.

Mockingbird does not implement persistent behavioral surveillance.
