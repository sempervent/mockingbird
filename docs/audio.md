# Audio

Canonical speech recognition input is 16-bit, 16 kHz, mono PCM.

## Devices

Prefer stable ALSA identifiers:

```text
plughw:CARD=A21,DEV=0
plughw:CARD=vc4hdmi0,DEV=0
```

```bash
uv run mockingbird devices
./scripts/audio-test.sh
```

## Capture

The native path uses `arecord` with an argument array. Capture is bounded by
`max_utterance_seconds` and `capture_timeout_seconds`. Uploads are bounded by
`max_upload_bytes`.

On the ALSA backend, capture streams frames locally, runs voice activity
detection, and stops after trailing silence or the maximum duration.

WAV files are validated and converted to the canonical format. Malformed
headers, excessive duration, and oversized payloads are rejected.

## Playback

Playback uses `aplay` and exclusive ownership so speech does not overlap.
Temporary WAV files are deleted after playback.

## Privacy

Wake-word frames are processed locally and are not retained. A bounded
pre-roll ring buffer holds at most five seconds of PCM and is cleared on
mute or stop. Microphone recordings are discarded unless
`privacy.retain_audio` is enabled. See [wakeword/privacy.md](wakeword/privacy.md).

## Half-duplex

While playback is active, the idle wake loop does not start a new conversation.

## Hardware status

ALSA capture and a short playback tone have been exercised on the Mockingbird
Pi. Full spoken appliance acceptance remains a separate commissioning step.
