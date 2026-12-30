# Wake-word privacy

Wake-word processing is local.

## When the microphone is open

- CLI, API, or push-to-talk capture opens the configured backend for that
  request.
- Idle wake detection opens capture only when `wakeword.enabled = true`, the
  provider is not `disabled`, the runtime is idle or degraded, and the
  microphone is not muted.
- `mockingbird wakeword listen` opens capture only after explicit operator
  invocation and prints that capture is active.

## Buffering

Recent PCM is kept in a bounded in-memory ring buffer, at most 5 seconds,
for pre-roll. The buffer is cleared on mute, stop, and after playback.

## When audio leaves the device

Audio is submitted to the STT provider only after a conversation starts.
Negative wake-word frames are not sent to AUDITUS. Audio before activation
is not transmitted.

## Discard

Ambient frames that do not start a conversation are overwritten by the ring
buffer and discarded. Diagnostic recording requires
`privacy.retain_audio` or an explicit diagnostic directory and must be
visible to the operator.

## Mute

Mute transitions to `MUTED`, stops wake detection, closes capture, and
clears buffered audio. Unmute returns to `IDLE`. Mute does not by itself
authorize transmission.

## Logs and metrics

Raw audio is not logged. Metrics use bounded labels and never include
transcripts or PCM.

Wake-word activation is not authentication and does not change BUTTER
authorization boundaries.
