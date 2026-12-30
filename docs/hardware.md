# Hardware

## Mockingbird Pi

- Raspberry Pi 4, 4 GB RAM
- Debian 13 Trixie, ARM64
- USB microphone: AIRHUG 21, `plughw:CARD=A21,DEV=0`
- HDMI display with speakers, `plughw:CARD=vc4hdmi0,DEV=0`

## Commissioning checklist

1. Confirm hostname `mockingbird` and DNS `mockingbird.gamehendge`.
2. Confirm the operator is in the `audio` group.
3. Run `uv run mockingbird devices`.
4. Run `./scripts/audio-test.sh` and listen for the tone.
5. Record a short utterance and confirm non-silent RMS.
6. Run `uv run mockingbird speak "I am Mockingbird. Gamehendge is listening."`
   with `tts.provider = "espeak"` and ALSA playback.
7. Confirm the HDMI display can open `http://127.0.0.1:8080`.
8. Confirm `/healthz`, `/readyz`, and `/metrics`.
9. Confirm AUDITUS separately on `pi-ai` before selecting it as STT.
10. Confirm Ollama on the configured inference host.
11. Confirm Prometheus on `bertha.gamehendge:9090`.
12. Do not mark physical appliance acceptance until a spoken request produces
    an audible answer on this hardware.

## Known hardware uncertainties

- Native Hailo Whisper inference has not been verified.
- AUDITUS is not deployed.
- Physical recording and playback remain unverified as a complete appliance
  conversation. Use [commissioning.md](commissioning.md) for the operator
  runbook.
- Idle CPU and memory budgets have not been accepted without a measured
  production run.

## pi-ai

Hailo remains on `pi-ai`. Do not install Hailo dependencies on Mockingbird.
The verified HEF path is
`/usr/local/hailo/resources/models/hailo10h/Whisper-Base.hef`.
That artifact has not yet been successfully exercised through the native
transcription API.
