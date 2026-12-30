# Wake word

Mockingbird can listen locally for an activation phrase. The default remains
disabled until an operator accepts a model.

## Selected engine

The selected engine is **sherpa-onnx** keyword spotting. Details are in
[engine-evaluation.md](engine-evaluation.md).

## What this is not

- The energy provider is a loudness trigger.
- A transcript containing "mockingbird" is not wake-word detection.
- AUDITUS is not used for continuous activation detection.
- Wake-word activation is not authentication.

## Default configuration

```toml
[wakeword]
provider = "disabled"
enabled = false
```

Example files:

- `config/mockingbird.wakeword-mock.toml`
- `config/mockingbird.wakeword-eval.toml`
- `config/mockingbird.wakeword-reference.toml`
- `config/mockingbird.wakeword-mockingbird.toml`

## Related documents

- [training.md](training.md)
- [evaluation.md](evaluation.md)
- [calibration.md](calibration.md)
- [privacy.md](privacy.md)
- [commissioning.md](commissioning.md)
- [ADR 0011](../adr/0011-local-wakeword.md)
