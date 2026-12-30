# Changelog

## 0.1.0-alpha.1

Provisional software milestone. This is not physical appliance acceptance.

### Implemented

- Typed configuration with file, environment, and CLI precedence
- Replaceable STT, LLM, TTS, VAD, and wake-word providers
- Mock pipeline that runs without hardware or network services
- Ollama, OpenAI-compatible, eSpeak NG, and AUDITUS-shaped adapters
- Explicit runtime state machine
- Ambient web UI, metrics, notifications, and read-only Prometheus queries
- Native and container deployment definitions
- Independent statement and branch coverage gates

### Simulated and verified

- Mock wake-to-idle conversation returning to `IDLE`
- Mock providers identified in simulate output
- Mock telemetry labeled as simulated

### Externally verified

- None in this milestone. Remote Ollama and Prometheus checks belong to
  hardware commissioning.

### Physically verified

- None. Capture, playback, and a spoken appliance conversation remain
  operator commissioning work.

### Unimplemented or blocked

- AUDITUS is not deployed
- Native Hailo Whisper inference is unverified
- A custom Mockingbird wake word is untrained
- Physical audio acceptance is outstanding
- Licensing remains an owner decision
