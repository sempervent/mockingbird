# Calibration

`mockingbird wakeword calibrate` sweeps `threshold` and `keywords_score` on
the validation split only. It refuses `--split test`.

Selection prefers rows that meet recall >= 95% and false activations
<= 0.1/hour when that rate can be computed. If no row meets both, the sweep
still returns the best available validation row and the limitation must be
reported.

After a provisional pair is chosen, run the harness on the held-out test
split without further tuning.

Offline evaluation appends `eval_trailing_silence_ms` so the streaming
decoder can emit a keyword after the phrase ends. Live capture already
continues after speech.

Suggested starting point from synthetic sweeps, not a production acceptance:

```toml
threshold = 0.1
keywords_score = 4.0
use_int8 = false
num_trailing_blanks = 8
eval_trailing_silence_ms = 800
```

On `synthetic-v2` validation, the selected pair was `threshold = 0.1` and
`keywords_score = 4.0`. That pair reached 90% primary recall and still
produced false activations on `mockingbirds`. It is a provisional synthetic
operating point, not household acceptance.

Physical commissioning may change these values. Keep `enabled = false` until
the operator accepts the detector.
