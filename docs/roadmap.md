# Roadmap

## 0.1.0-alpha.1

Software appliance with mock pipeline, replaceable providers, UI, metrics,
and deployment definitions.

Status of this milestone:

| Area | Status |
| --- | --- |
| Mock conversation pipeline | Simulated and verified |
| Provider adapters | Implemented |
| Independent coverage gates | Implemented |
| Remote Ollama | Unverified in this session |
| AUDITUS | Unimplemented; service not deployed |
| Physical capture and playback | Unverified |
| Spoken appliance conversation | Unverified |
| Hailo inference | Blocked on later `pi-ai` work |
| Custom wake word | Local sherpa-onnx path implemented; physical acceptance open |
| License | Operator decision |

## Next milestone

Hardware acceptance on the Mockingbird Pi. Follow
[commissioning.md](commissioning.md):

- USB microphone diagnostics
- capture measurements for ambient silence and speech
- human-confirmed playback
- remote Ollama check
- AUDITUS connectivity probe
- first physical spoken conversation with recorded timings

## Later

- Deploy and verify AUDITUS on `pi-ai`
- Verify native Hailo Whisper inference
- Train or reject a custom Mockingbird wake word
- Echo cancellation and barge-in
- Optional Piper or Kokoro TTS on a stronger host
- Independently verified BUTTER observation API
- Hermes integration after its API is established
- Mac Studio inference migration by configuration only

## Known uncertainties

- Native Hailo Whisper inference not yet verified
- AUDITUS HTTP service not yet deployed
- Physical Mockingbird wake-word acceptance not yet completed
- Physical audio recording and playback not yet accepted as a complete
  appliance conversation
- Hermes integration API not yet established
- BUTTER interface requires independent verification
- Mac Studio inference infrastructure not yet present
