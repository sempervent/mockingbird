# Physical wake-word commissioning

This runbook is prepared for an operator. It is not executed automatically.
Do not retain real microphone samples without explicit consent.

Physical acoustic acceptance remains open until this session is completed
and the operator approves threshold and behavior.

## Preconditions

- Model files installed under `var/wakeword/models/`
- `wakeword.provider = "sherpa-onnx"`
- `wakeword.enabled` still false until the operator chooses to test
- AUDITUS is not used for wake detection
- A human observer is present

## Distances

Repeat the activation phrase at:

- 0.5 m
- 1 m
- 2 m
- 3 m

## Conditions

- quiet room
- ordinary conversation
- television
- music
- different speaking volumes
- different speaker orientations
- no pause after the wake phrase
- short pause
- long pause
- repeated activation
- notification playback
- microphone mute

## Commands

```bash
uv run mockingbird --config config/mockingbird.wakeword-mockingbird.toml wakeword doctor
# Set enabled = true only for the attended session.
uv run mockingbird --config /path/to/attended.toml wakeword listen --seconds 30
```

Use `--converse` only when a full conversation test is intended.

## Record

For each trial record true activations, missed activations, and false
activations. Confirm that:

- the UI shows listening, detection, recording, suppression, mute, and error
- notification playback does not activate the detector
- mute closes capture and clears the buffer
- no ambient audio is transmitted before activation

## Consent

Ask before keeping any WAV from the physical microphone. If consent is not
given, keep only counts and timings.
