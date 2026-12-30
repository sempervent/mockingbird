# Architecture

Mockingbird is an interface. Capture, wake detection, transcription, reasoning,
speech, display, and telemetry are separate replaceable parts.

```mermaid
flowchart TB
    subgraph appliance [Mockingbird appliance]
        Mic[ALSA capture]
        Wake[Local wake / PTT / CLI]
        VAD[Voice activity detection]
        Runtime[Async state machine]
        UI[Ambient display]
        API[Local HTTP API]
        Metrics[Prometheus metrics]
    end
    Mic --> Wake
    Wake --> VAD
    VAD --> Runtime
    Runtime --> STT[STT provider]
    Runtime --> LLM[LLM provider]
    Runtime --> TTS[TTS provider]
    TTS --> Spk[ALSA playback]
    Runtime --> API
    API --> UI
    Runtime --> Metrics
    Runtime --> Prom[Read-only Prometheus]
    Runtime --> Butter[BUTTER observation contract]
```

## Runtime

The appliance uses an explicit state machine:

`STARTING`, `IDLE`, `LISTENING`, `TRANSCRIBING`, `THINKING`, `SPEAKING`,
`INTERRUPTED`, `DEGRADED`, `MUTED`, `STOPPING`.

A provider failure degrades the current conversation and returns toward idle.
It does not terminate the process.

## Half-duplex

While Mockingbird is speaking, wake-word detection does not treat its own voice
as a new request. Echo cancellation and barge-in are later work.

## Display

The graphical interface is optional. The runtime continues if the browser
crashes. The UI reads state through HTTP and server-sent events.

## Trust

Transcripts, model output, notifications, and provider metadata are untrusted.
Infrastructure-changing operations belong to independently enforced interfaces
such as BUTTER.
