# Hardware commissioning runbook

This runbook is for the next operator session on the Mockingbird Raspberry Pi.
Do not treat software simulation as physical acceptance.

Operation CONSERVATIO prepared these commands. It did not execute them.

Physical audio commissioning, AUDITUS deployment, Hailo inference, and
wake-word experimentation remain deferred until this runbook is run on the
appliance.

Canonical speech format:

```text
16000 Hz
mono
signed 16-bit PCM
```

Capture device:

```text
plughw:CARD=A21,DEV=0
```

Playback device:

```text
plughw:CARD=vc4hdmi0,DEV=0
```

Work in a dedicated directory so recordings stay out of Git:

```bash
mkdir -p "$HOME/mockingbird-commissioning"
cd "$HOME/mockingbird-commissioning"
```

Do not commit WAV files, transcripts, or this session's measurements.

## A. USB microphone diagnostics

Confirm ALSA can see the capture hardware. Do not assume the AIRHUG 21
exposes a particular mixer element.

```bash
arecord -l
arecord -L
amixer -c A21 scontents
amixer -c A21 controls
```

Record the card index, device index, and every capture-related control name
that `amixer` actually prints. Inspect capture gain and mute from that list.
If `A21` is not the card identifier, stop and record the identifier that
`arecord -l` reports.

Also enumerate devices through Mockingbird:

```bash
uv run mockingbird devices
```

## B. Capture testing

Record two ten-second samples in the canonical format: first ambient silence,
then deliberate speech.

Ambient silence:

```bash
arecord -D plughw:CARD=A21,DEV=0 -f S16_LE -r 16000 -c 1 -d 10 ambient.wav
```

Spoken sample. Speak a normal sentence toward the microphone for the full
ten seconds:

```bash
arecord -D plughw:CARD=A21,DEV=0 -f S16_LE -r 16000 -c 1 -d 10 speech.wav
```

Measure RMS, peak, dBFS, clipping, and silence fraction for each file:

```bash
python3 - ambient.wav speech.wav <<'PY'
import array
import math
import sys
import wave

FULL_SCALE = 32767.0
CLIP_PEAK = 32700
SILENCE_ABS = 250

def dbfs(value: float) -> float:
    if value <= 0.0:
        return float("-inf")
    return 20.0 * math.log10(value / FULL_SCALE)

def measure(path: str) -> None:
    with wave.open(path, "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    count = max(1, len(samples))
    peak = max((abs(sample) for sample in samples), default=0)
    rms = math.sqrt(sum(sample * sample for sample in samples) / count)
    clipped = sum(1 for sample in samples if abs(sample) >= CLIP_PEAK)
    silent = sum(1 for sample in samples if abs(sample) < SILENCE_ABS)
    print(f"file={path}")
    print(f"  format channels={channels} width={width} rate={rate}")
    print(f"  rms={rms:.2f}")
    print(f"  peak={peak}")
    print(f"  rms_dbfs={dbfs(rms):.2f}")
    print(f"  peak_dbfs={dbfs(peak):.2f}")
    print(f"  clipping_samples={clipped}")
    print(f"  clipping_fraction={clipped / count:.6f}")
    print(f"  silence_fraction={silent / count:.6f}")

for path in sys.argv[1:]:
    measure(path)
PY
```

Compare the ambient and speech measurements together:

- Speech RMS and peak should be clearly higher than ambient.
- Speech silence fraction should be clearly lower than ambient.
- Clipping fraction should stay near zero on both files.
- Canonical format must be 1 channel, 2-byte samples, 16000 Hz.

A single amplitude threshold is not sufficient for acceptance. Record both
files' full measurement sets and the comparison.

## C. Playback testing

Play a short tone, then a spoken sentence. A zero subprocess exit code is
not evidence of audible playback. A human must confirm intelligible sound.

```bash
python3 - tone.wav <<'PY'
import math
import struct
import wave

path = "tone.wav"
rate = 16000
duration = 1.0
freq = 440.0
with wave.open(path, "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(rate)
    frames = bytearray()
    for index in range(int(rate * duration)):
        sample = int(8000 * math.sin(2 * math.pi * freq * index / rate))
        frames.extend(struct.pack("<h", sample))
    handle.writeframes(frames)
PY
aplay -D plughw:CARD=vc4hdmi0,DEV=0 -q tone.wav
```

Then synthesize and play speech with the native path, after configuring
`tts.provider = "espeak"` and ALSA playback:

```bash
uv run mockingbird --config config/mockingbird.example.toml speak \
  "I am Mockingbird. Gamehendge is listening."
```

If the example configuration still points at undeployed AUDITUS, use a local
copy that keeps mock STT and LLM while selecting eSpeak and ALSA playback.
Record the human confirmation: intelligible, distorted, silent, or wrong
device.

## D. Remote Ollama testing

Endpoint:

```text
http://poster_nutbag.gamehendge:11434
```

Model:

```text
qwen2.5:7b
```

```bash
curl -fsS http://poster_nutbag.gamehendge:11434/api/tags
curl -fsS http://poster_nutbag.gamehendge:11434/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5:7b","prompt":"Reply with the single word ready.","stream":false}'
```

Then exercise the Mockingbird adapter with mock STT and TTS if desired:

```bash
MOCKINGBIRD_LLM__PROVIDER=ollama \
MOCKINGBIRD_LLM__BASE_URL=http://poster_nutbag.gamehendge:11434 \
MOCKINGBIRD_LLM__MODEL=qwen2.5:7b \
uv run mockingbird --config config/mockingbird.mock.toml chat --once "Hello"
```

Record HTTP status, model presence, and whether the reply is usable spoken
text. This step verifies remote inference. It does not verify physical audio.

## E. AUDITUS connectivity

Proposed endpoint:

```text
http://pi-ai.gamehendge:8001/v1
```

AUDITUS is not deployed yet. Probe the proposed address and record the
actual result. A connection failure is the expected current state.

```bash
curl -fsS -m 5 http://pi-ai.gamehendge:8001/v1/models || true
curl -fsS -m 5 http://pi-ai.gamehendge:8001/healthz || true
```

Do not select `stt.provider = "auditus"` for the first spoken conversation
unless this probe shows a live service. Mockingbird must report AUDITUS as
unavailable when it is down. It must not fabricate a transcription.

Hailo inference on `pi-ai` remains a separate later task. Do not install
Hailo dependencies on Mockingbird.

## F. First physical spoken conversation

Use a configuration with:

- `audio.backend = "alsa"`
- capture `plughw:CARD=A21,DEV=0`
- playback `plughw:CARD=vc4hdmi0,DEV=0`
- a live STT provider, or a documented temporary CPU STT extra if AUDITUS
  is still down
- `llm.provider = "ollama"` against `poster_nutbag.gamehendge`
- `tts.provider = "espeak"`
- wake word remaining `disabled` unless a later experiment explicitly
  enables a trigger

Suggested first path, after the operator has accepted capture and playback:

```bash
uv run mockingbird --config /etc/mockingbird/mockingbird.toml doctor
uv run mockingbird --config /etc/mockingbird/mockingbird.toml listen
uv run mockingbird --config /etc/mockingbird/mockingbird.toml serve
```

Speak one request after `listen` starts, or use the local API listen
endpoint once `serve` is running on localhost.

Record timings for:

- capture
- transcription
- LLM response
- TTS generation
- playback
- total end-to-end duration

Keep the appliance on localhost unless LAN exposure and tokens are
explicitly configured. Do not enable a persistent systemd service until
the operator accepts this conversation.

## Acceptance report template

```text
Mockingbird hardware commissioning report
Date:
Operator:
Host:
Git commit:

A. Microphone diagnostics
arecord -l card/device:
arecord -L selected PCM:
amixer capture controls observed:
capture gain:
mute state:
notes:

B. Capture
ambient.wav:
  rms:
  peak:
  rms_dbfs:
  peak_dbfs:
  clipping_fraction:
  silence_fraction:
speech.wav:
  rms:
  peak:
  rms_dbfs:
  peak_dbfs:
  clipping_fraction:
  silence_fraction:
canonical format confirmed: yes/no
speech clearly above ambient: yes/no
clipping acceptable: yes/no
accepted: yes/no

C. Playback
tone heard: yes/no
spoken sentence intelligible: yes/no
device used:
human confirmation:
accepted: yes/no

D. Ollama
endpoint reachable: yes/no
model qwen2.5:7b present: yes/no
sample reply usable: yes/no
accepted: yes/no

E. AUDITUS
endpoint probed:
service deployed: yes/no
result:
accepted as STT: yes/no

F. First spoken conversation
STT provider used:
LLM provider used:
TTS provider used:
capture_seconds:
transcription_seconds:
llm_seconds:
tts_seconds:
playback_seconds:
end_to_end_seconds:
transcript:
spoken reply:
human confirmation of audible answer: yes/no
accepted: yes/no

Unresolved issues:
Physical appliance acceptance: granted / withheld
```

Physical appliance acceptance requires a spoken request and an audible
answer on this hardware. Simulated pipeline success is a separate software
result.
