# ADR 0011: Local sherpa-onnx wake word

## Status

Accepted for software integration. Physical acoustic acceptance remains open.

## Context

Mockingbird needs a local activation detector for the English phrase
"Mockingbird", with "Hey Mockingbird" as a secondary candidate. The detector
must not be a loudness trigger, a transcript substring matcher, or a
continuously running remote Whisper service.

Engine evaluation on the Raspberry Pi 4 target (Python 3.13.5, ARM64) found:

- `openwakeword` 0.6.0 cannot install because `tflite-runtime` has no CPython
  3.13 Linux wheel. Unpinned install resolved to 0.4.0.
- `pyopen-wakeword` 1.1.0 installs and can run pretrained phrases such as
  "hey jarvis", but it has no custom Mockingbird model.
- `pymicro-wakeword` 2.5.0 installs, but the pretrained "hey jarvis" model did
  not fire on synthetic reference audio at the default cutoff.
- `sherpa-onnx` 2.0.4 installs on CPython 3.13 ARM64, supports open-vocabulary
  English keywords, and detected synthetic "Mockingbird" and "Hey Mockingbird"
  clips at measured thresholds.

## Decision

Use sherpa-onnx keyword spotting with the Apache-2.0
`sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01` model. Custom phrases
are keyword token files, not a newly trained binary classifier.

Keep the default provider `disabled` and `enabled = false`. Keep
`pyopen-wakeword` as an optional pretrained-phrase extra. Keep the energy
provider labeled as a loudness trigger.

Inference stays in-process. The main application remains on Python 3.13.
Model binaries are not committed.

## Consequences

Hands-free activation can be tested offline with WAV files. Household
microphone performance is a separate commissioning gate. sherpa-onnx hits are
keyword detections, not calibrated probabilities.
