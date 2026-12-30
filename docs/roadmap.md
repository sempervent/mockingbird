# Roadmap

## 0.1.0-alpha.1

Software appliance with mock pipeline, replaceable providers, UI, metrics,
and deployment definitions.

## Next milestone

Hardware acceptance on the Mockingbird Pi:

- spoken request
- audible response from a real inference provider
- measured idle RAM and CPU
- measured conversational latency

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
- Custom Mockingbird wake word not yet trained
- Physical audio recording and playback not yet accepted as a complete
  appliance conversation
- Hermes integration API not yet established
- BUTTER interface requires independent verification
- Mac Studio inference infrastructure not yet present
