# Mockingbird

Mockingbird is a self-hosted, voice-first ambient interface to Gamehendge.

It is a persistent sensory and conversational appliance. It is not an operating
system, a language model, or a general-purpose autonomous execution agent.

The primary experience is hands-free interaction through a microphone and
speakers. A dedicated display is optional. Routine voice interaction does not
require the graphical interface.

## What Mockingbird is not

- It is not the intelligence. Inference stays on replaceable providers.
- It does not execute arbitrary commands suggested by a language model.
- It does not treat a wake word or a spoken "yes" as proof of identity.
- It does not continuously stream ambient audio to a remote service by default.
- It does not require Kubernetes or a public cloud.

## Gamehendge context

Mockingbird runs on the Raspberry Pi named `mockingbird` and talks to other
Gamehendge hosts by DNS name:

| Role | Host | Notes |
| --- | --- | --- |
| Appliance | `mockingbird.gamehendge` | Capture, playback, runtime, UI |
| Speech recognition | `pi-ai.gamehendge` | AUDITUS is proposed, not yet deployed |
| Language inference | `poster_nutbag.gamehendge:11434` | Temporary Ollama server |
| Observability | `bertha.gamehendge:9090` | Prometheus |
| Operations | `errand-wolfe.gamehendge` | BUTTER; contract not yet verified |
| Build / future TTS | `wilson.gamehendge` | Auxiliary compute |

Migrating the language-model server requires configuration changes only.

## Architecture

```mermaid
flowchart LR
    Mic[Microphone] --> Wake[Local wake / PTT / CLI]
    Wake --> Listen[Listen and VAD]
    Listen --> STT[STT provider]
    STT --> Think[Intent or LLM provider]
    Think --> TTS[TTS provider]
    TTS --> Spk[Speakers]
    Runtime[Appliance runtime] --> API[Local HTTP API]
    API --> UI[Ambient display]
    Runtime --> Prom[Prometheus metrics]
    Think --> Mon[Read-only Prometheus queries]
```

Canonical speech audio is 16-bit, 16 kHz, mono PCM.

Default bind address is `127.0.0.1:8080`.

## Installation

```bash
uv sync --locked
```

System packages used by the native audio path:

```bash
sudo apt-get install -y alsa-utils espeak-ng ffmpeg
```

Do not install Hailo dependencies on Mockingbird.

## Quick start: mock / demo mode

```bash
uv run mockingbird --config config/mockingbird.mock.toml doctor
uv run mockingbird --config config/mockingbird.mock.toml simulate
uv run mockingbird --config config/mockingbird.mock.toml chat --once "Hello"
uv run mockingbird --config config/mockingbird.mock.toml serve
uv run mockingbird --config config/mockingbird.mock.toml intend "Show the shopping list."
```

Open `http://127.0.0.1:8080` for the ambient display and
`http://127.0.0.1:8080/companion` for the companion interface.

## Real-provider configuration

Copy `config/mockingbird.example.toml` and select providers:

```toml
[stt]
provider = "auditus"
base_url = "http://pi-ai.gamehendge:8001/v1"

[llm]
provider = "ollama"
base_url = "http://poster_nutbag.gamehendge:11434"
model = "qwen2.5:7b"

[tts]
provider = "espeak"
```

AUDITUS is not assumed to exist. If it is down, Mockingbird reports the STT
provider as unavailable. It does not fabricate a successful transcription.

## Hardware requirements

- Raspberry Pi 4 or equivalent
- USB microphone, currently AIRHUG 21
- HDMI display with speakers, currently HDMI0
- ALSA capture `plughw:CARD=A21,DEV=0`
- ALSA playback `plughw:CARD=vc4hdmi0,DEV=0`

Physical recording and playback still require operator acceptance. See
`docs/hardware.md` and `docs/commissioning.md`.

## Audio diagnostics

```bash
uv run mockingbird devices
./scripts/audio-test.sh
uv run mockingbird listen --file sample.wav
uv run mockingbird speak "I am Mockingbird. Gamehendge is listening."
```

## Security and privacy

- Microphone recordings are not retained unless diagnostic retention is enabled.
- Transcripts and conversations are not retained by default.
- Logs omit secrets, raw audio, and transcripts by default.
- Administrative endpoints require authentication when exposed beyond localhost.
- There is no unauthenticated public speech endpoint.
- Language-model output is untrusted data.

See `docs/security.md`.

## Deployment

Native systemd deployment is preferred for direct ALSA access. Container
deployment is supported for reproducibility, with explicit device mounts and
without privileged mode as the default.

See `docs/installation.md`.

## Current status

Milestone: `0.1.0-alpha.1`. This is a software baseline, not full appliance
acceptance.

| Area | Status |
| --- | --- |
| Mock conversation pipeline | Simulated and verified |
| Provider adapters and runtime | Implemented |
| Independent coverage gates | Implemented |
| Remote Ollama | Not verified in this milestone |
| Physical capture and playback | Not physically verified |
| Spoken appliance conversation | Not physically verified |
| AUDITUS HTTP service | Unimplemented; not deployed |
| Native Hailo Whisper inference | Unverified |
| Custom "Mockingbird" wake word | Local sherpa-onnx keyword spotting implemented; physical acceptance open |
| Hermes integration | Unimplemented |
| BUTTER API | Unverified |
| Mac Studio inference | Not present |
| License | Owner decision |

The energy wake provider is a loudness trigger. It does not recognize a spoken
phrase. Mock providers are labeled `mock` and must not be treated as production
inference.

Hardware commissioning commands are in `docs/commissioning.md`.

## Development commands

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest --cov=mockingbird --cov-branch --cov-report=term-missing --cov-report=json
uv run python scripts/check_coverage.py coverage.json
uv run mkdocs build --strict
uv run mockingbird --help
uv run mockingbird doctor
```

## CLI

| Command | Purpose |
| --- | --- |
| `mockingbird doctor` | Check configuration, providers, and local readiness |
| `mockingbird serve` | Run the runtime, API, and ambient UI |
| `mockingbird chat` | Multi-turn text conversation |
| `mockingbird listen` | Capture or load audio and transcribe it |
| `mockingbird speak` | Synthesize and play a sentence |
| `mockingbird devices` | Enumerate capture and playback devices |
| `mockingbird status` | Print provider health |
| `mockingbird benchmark` | Time the simulated pipeline |
| `mockingbird simulate` | Run one mock wake-to-idle conversation |

## License

No open-source license has been selected. Licensing remains with the owner.
