# Engine evaluation

Evaluation host: Raspberry Pi 4, Debian 13 Trixie, aarch64, Python 3.13.5.
Experimental packages were installed in isolated virtual environments under
`/tmp/vigilia-eval`. The production Mockingbird environment was not used for
those install tests.

## Candidates

| Engine | Package tested | Upstream | Code license | Python 3.13 ARM64 |
| --- | --- | --- | --- | --- |
| openWakeWord | `openwakeword` 0.6.0 failed; unpinned install gave 0.4.0 | https://github.com/dscripka/openWakeWord | Apache-2.0 | 0.6.0 no; 0.4.0 yes |
| pyopen-wakeword | `pyopen-wakeword` 1.1.0 | https://github.com/rhasspy/pyopen-wakeword | Apache-2.0 | yes |
| sherpa-onnx KWS | `sherpa-onnx` 2.0.4 | https://github.com/k2-fsa/sherpa-onnx | Apache-2.0 | yes |
| microWakeWord | `pymicro-wakeword` 2.5.0 | https://github.com/OHF-Voice/micro-wake-word | Apache-2.0 | yes |

## openWakeWord

- Requested `openwakeword==0.6.0` was unsatisfiable: `tflite-runtime` has no
  CPython 3.13 Linux wheel.
- Unpinned `uv pip install openwakeword` installed 0.4.0.
- 0.4.0 loaded bundled ONNX models and could score synthetic "hey jarvis"
  audio.
- Pretrained openWakeWord models are published as CC BY-NC-SA 4.0.
- Custom phrases require the upstream training workflow and extra data.
- Frame audio is 16 kHz 16-bit PCM. Inference can run offline after models
  are present.

Rejected as the custom Mockingbird engine because 0.6.0 does not install on
the target Python, and custom training is still required.

## pyopen-wakeword

- Installed on Python 3.13 ARM64.
- Vendored TFLite runtime; builtin models: okay nabu, hey jarvis, hey mycroft,
  alexa, hey rhasspy.
- The previous Mockingbird adapter called `OpenWakeWordFeatures()` with no
  arguments. The installed 1.1.0 API requires `from_builtin()`.
- Isolated CLI tests detected synthetic "hey jarvis" and rejected the small
  negative set used during evaluation.
- No custom "Mockingbird" model is shipped.

Kept as an optional pretrained-phrase provider. Not selected for the custom
phrase.

## sherpa-onnx keyword spotting

- `sherpa-onnx` 2.0.4 installed from a CPython 3.13 aarch64 wheel.
- Native runtime is the sherpa-onnx / ONNX Runtime stack bundled with the
  wheel. No Hailo dependency.
- Model: `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`.
- Archive SHA256:
  `f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a`.
- Model card license: Apache License 2.0.
- Audio: 16 kHz mono. The Python API accepts streaming float waveforms.
- Custom keywords are BPE token lines. No extra neural training is required
  to try a new English phrase.
- `KeywordSpotter.get_result()` returns the keyword string. Timestamps from
  the tested 2.0.4 binding were empty. Scores are therefore reported as
  keyword hits, not calibrated probabilities.
- Bundled test WAV `0.wav` produced `LIGHT UP` at 3.99 s, and `1.wav`
  produced `LOVELY CHILD` at 6.87 s, using `test_wavs/test_keywords.txt` at
  threshold 0.25. `FOREVER` is present in the `1.wav` transcript and was not
  reported in that run.
- A synthetic "hey jarvis" clip produced `HEY_JARVIS`. A synthetic "hello"
  clip produced no detection.
- Measured real-time factor on those clips was about 0.15.

Selected.

## microWakeWord

- `pymicro-wakeword` 2.5.0 installed on Python 3.13 ARM64.
- Builtin phrases include okay nabu, hey jarvis, hey mycroft, and alexa.
- Default cutoff is high (about 0.97). Synthetic eSpeak "hey jarvis" produced
  near-zero probabilities and no detection.
- Training targets the ESPHome / TFLite workflow, not an in-process Python
  3.13 custom-phrase path.

Rejected for this operation.

## Decision

Select sherpa-onnx. It is the only evaluated engine that both runs on the
target interpreter and can spot the custom English phrase without a separate
training job. Physical microphone acceptance is still open.
