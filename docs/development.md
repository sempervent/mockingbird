# Development

## Setup

```bash
uv sync --locked
```

## Quality gates

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest --cov=mockingbird --cov-branch --cov-report=term-missing --cov-report=json
uv run python scripts/check_coverage.py coverage.json
uv run mkdocs build --strict
```

## CLI

| Command | Purpose | Expected output |
| --- | --- | --- |
| `mockingbird --help` | Show commands | Help text and command list |
| `mockingbird doctor` | Check config, providers, audio | Per-provider `ok` or `UNAVAILABLE` |
| `mockingbird serve` | Run runtime, API, and UI | Process stays up; UI on the bind address |
| `mockingbird chat` | Text conversation | Assistant replies; `/quit` exits |
| `mockingbird listen` | Capture or load WAV and transcribe | JSON transcription result |
| `mockingbird speak TEXT` | Synthesize and play | Confirmation of spoken text |
| `mockingbird devices` | Enumerate audio devices | Capture and playback lists |
| `mockingbird status` | Provider health | JSON status |
| `mockingbird benchmark` | Time the simulated pipeline | Median and p95 seconds |
| `mockingbird simulate` | One mock conversation | JSON state, transcript, response |

```bash
uv run mockingbird --config config/mockingbird.mock.toml simulate
uv run mockingbird --config config/mockingbird.mock.toml listen --file tests/fixtures/sample.wav
uv run mockingbird chat --once "Hello"
```

## Tests

Default tests run without a microphone, speakers, GPU, Hailo, Ollama, or
internet access after dependencies are installed.

```bash
uv run pytest
uv run pytest -m hardware
uv run pytest -m external
```

Hardware and external tests are skipped in ordinary CI.

## Optional extras

```bash
uv sync --extra cpu-stt
uv sync --extra silero
uv sync --extra wakeword
uv sync --extra sherpa
uv sync --extra sounddevice
```

These extras are isolated from the baseline installation.
