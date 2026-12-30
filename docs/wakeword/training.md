# Training and custom keywords

## Selected workflow

sherpa-onnx keyword spotting does not train a new binary classifier for
"Mockingbird". The pretrained zipformer model is an English BPE speech
recognizer with keyword constraints at decode time.

Custom activation is configured by:

1. Fetching the Apache-2.0 KWS model into `var/wakeword/models/`.
2. Providing a keywords file such as `config/keywords/mockingbird-both.txt`.
3. Calibrating `threshold` and `keywords_score` on validation audio.

```bash
./scripts/wakeword/fetch_kws_model.sh
```

Keyword lines currently used:

```text
▁MO CK ING B IR D @MOCKINGBIRD
▁HE Y ▁MO CK ING B IR D @HEY_MOCKINGBIRD
```

These tokens were produced with the model `bpe.model` and SentencePiece.

## What is not required

- A new neural architecture
- ONNX or TFLite export of a Mockingbird-specific classifier
- Hailo
- Continuous AUDITUS transcription

## If a later binary classifier is required

openWakeWord and microWakeWord custom training remain documented fallbacks.
They were not required after sherpa-onnx spotted the target phrases on
synthetic audio.

Training hosts named for this operation:

- `wilson.gamehendge` answered ping; SSH public-key authentication was denied.
- `poster_nutbag.gamehendge` answered ping; SSH port 22 refused connections.

Do not train large models on the Raspberry Pi. If a later classifier is
needed, run the upstream notebook or icefall recipe on an available training
host and record Python version, framework versions, seeds, dataset licenses,
and the exported artifact checksum.

## Dataset generation

```bash
uv run python scripts/wakeword/generate_dataset.py \
  --out var/wakeword/datasets/synthetic-v2 \
  --piper /path/to/piper \
  --voices-dir var/wakeword/voices
```

Generated audio stays under `var/` and is not committed.

## Model artifact

- name: `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`
- wake phrases: `MOCKINGBIRD`, `HEY_MOCKINGBIRD`
- architecture: zipformer transducer KWS, BPE, 3.3M parameters
- runtime: sherpa-onnx 2.0.4, fp32 ONNX, CPU
- license: Apache License 2.0
- archive SHA256: `f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a`
- encoder fp32 SHA256: `063fbc1aeae8a9b574607a331a00e60371846ef9eaa3c1d9ea48176665dfc693`
- decoder fp32 SHA256: `f61ebd3eed3773a44d088d53dfae92dbb6aec4839f4dcaee2d402414741663a3`
- joiner fp32 SHA256: `0d7a37e749d8055223029318d6ffae82db1dae2d315d0892a68ba5dad17c1d2d`
- keywords file: `config/keywords/mockingbird-both.txt`
- keywords SHA256: `69219859d970ba8b68dca420840f7558d7d09b2958b15ad60beee0f6ebe45385`
- retrieval: `./scripts/wakeword/fetch_kws_model.sh`

The model binary is not committed.

Primary positive phrases: `mockingbird` and `hey mockingbird`. The
conversational form `the mockingbird sings` is labeled `embedded_positive`
and reported separately from primary recall.

Hard negatives include `mocking`, `mockingbirds`, `mockingjay`,
`hummingbird`, `blackbird`, `mocking board`, `mocking word`, and
`morning bird`. Secondary-phrase negatives include `hey` without
`mockingbird`.

Voices:

- eSpeak NG English voices for local synthesis
- Piper `en_US-ljspeech-medium`, whose model card lists LJ Speech as public
  domain
- Piper `en_US-kristin-medium`, `en_US-john-medium`, `en_US-norman-medium`,
  and `en_GB-cori-high`, whose model cards list LibriVox public-domain audio

`en_US-john-medium` is fine-tuned from Kristin, so both voices stay in the
training split.

Do not use household recordings without explicit authorization. Do not upload
household audio to external services.

Piper `en_GB-alan-medium` is all-rights-reserved and is not used. Lessac and
lessac-derived voices have research or ancestry restrictions and are not used
for this dataset. Amy has no documented recording license and is not used.
