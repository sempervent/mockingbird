# Offline evaluation

Offline commands do not open the microphone.

```bash
uv run mockingbird wakeword evaluate --file sample.wav
uv run mockingbird wakeword benchmark --manifest var/wakeword/datasets/synthetic-v2/manifest.json
uv run mockingbird wakeword calibrate --manifest var/wakeword/datasets/synthetic-v2/manifest.json
uv run mockingbird wakeword benchmark --file var/wakeword/eval/negative-10min.wav --realtime
```

The evaluator reports the provider's actual output:

- model identifier
- audio duration
- frame size
- detection timestamps
- confidence only when the provider supplies a numeric score
- configured threshold
- inference latency
- processing speed
- detection count

sherpa-onnx returns a keyword hit. That hit is not converted into a fake
probability.

## Metrics

Clip labels produce true positives, false positives, true negatives, and
false negatives. Continuous or long negative files use event-level counting
with the configured cooldown.

False activations per hour use the evaluated negative audio duration:

```text
false_events / (negative_seconds / 3600)
```

If the negative set is shorter than the duration needed to support a
0.1/hour target, the report must say so. Ten minutes of negatives cannot
demonstrate that target by themselves.

## Splits

Manifests record source identifier, phrase, speaker, augmentation, split,
license, and SHA256. The harness rejects duplicate hashes or source IDs
across splits. Thresholds are selected on validation data, then applied once
to the held-out test split.

Synthetic results must be labeled synthetic. They are not household
performance.

## Engineering targets

These are targets, not assumed results:

- positive recall >= 95%
- false activations <= 0.1 per hour
- median detection latency <= 300 ms
- p95 detection latency <= 600 ms

Latency is measured from the annotated end of the activation phrase.

## Measured synthetic results

These numbers are from `synthetic-v2` on the Raspberry Pi 4. They are not
household acoustic acceptance.

Dataset:

- 481 synthetic items, 1045 s total
- train: 26 primary positives, 13 embedded positives, 210 negatives
- validation: 10 primary positives, 5 embedded positives, 82 negatives,
  180.88 s negative audio
- test: 14 primary positives, 7 embedded positives, 114 negatives,
  248.18 s negative audio
- speakers are split by voice family; John stays with Kristin because that
  voice is fine-tuned from Kristin

Validation calibration selected `threshold = 0.1` and `keywords_score = 4.0`.
No sweep row met both recall >= 95% and false activations <= 0.1/hour.

Held-out test at that operating point:

- primary recall 9/14 = 64.3%
- precision 75%
- false activations 3, all on `mockingbirds`
- false activations per hour 43.5 on 248 s of negatives
- embedded-phrase recall 1/7
- median detection latency 459 ms
- p95 detection latency 609 ms
- Piper `en_GB-cori-high` primary recall 6/6
- eSpeak `en-gb+m3` primary recall 3/4
- eSpeak `en-gb-scotland` primary recall 0/4

A 600 s synthetic negative stream produced 5 `MOCKINGBIRD` events, or
30 false activations per hour. Ten minutes cannot demonstrate a 0.1/hour
target. The 95% recall, 0.1/hour, and 300 ms median latency targets were
not met on this synthetic set.

## Resource measurements

A 600 s real-time streaming benchmark on the Raspberry Pi 4, using the
fp32 model and the 10-minute synthetic negative file:

- real-time factor 1.000
- mean frame latency 5.0 ms
- max frame latency 106 ms
- CPU 17.2% of one core, 4.3% of the 4-core host
- process RSS 142.6 MiB before the stream and 150.1 MiB after
- RSS growth during the stream 7.5 MiB
- peak RSS 199.6 MiB, including model load

Loading the fp32 model in a fresh process raised RSS from 52.0 MiB after
imports to 106.6 MiB. That increment is within the 150 MiB budget. The
streaming process also held the 19 MiB WAV used as the offline source.

The 15% of one core CPU target was exceeded. int8 models measured 16.1% of
one core on a 60 s real-time clip and reduced validation recall from 90% to
80%, so fp32 remains the selected runtime. The excess is the zipformer
decode cost on one Pi 4 core.

Mean frame latency stayed well below the 30 ms frame period. Occasional
frames exceeded 30 ms; the 10-minute run still finished in real time.

Physical microphone acceptance remains open.
