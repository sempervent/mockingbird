# AGENTS.md

## Purpose

Mockingbird is the voice-first ambient interface to Gamehendge. Keep it an
appliance: sensory, conversational, replaceable, and constrained.

## Development

- Use Python 3.13 and `uv`.
- Keep the src layout under `src/mockingbird`.
- Prefer established audio and HTTP components over custom DSP or model runtimes.
- Do not install Hailo dependencies on Mockingbird.
- Do not add cloud inference as a requirement.
- Do not introduce an open-source license without owner approval.

## Quality gates

These commands must pass:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest --cov=mockingbird --cov-branch --cov-report=term-missing --cov-report=json
uv run python scripts/check_coverage.py coverage.json
uv run mkdocs build --strict
```

Do not suppress legitimate lint or type errors solely to satisfy CI.

Default tests must run without a microphone, speakers, GPU, Hailo, Ollama, or
internet access after dependencies are installed.

Hardware and external-provider tests stay marked and skipped in ordinary CI.

## Coding standards

- Type public functions.
- Use subprocess argument arrays. Never interpolate user or model text into a shell.
- Treat transcripts, model output, notifications, and provider metadata as untrusted.
- Keep metric labels bounded. Never label metrics with transcript text or prompts.
- Redact secrets in logs and UI.
- Bind to localhost unless LAN exposure is explicitly configured.

## Deployment restrictions

- Do not deploy to production hardware automatically.
- Do not modify Bertha's Prometheus configuration.
- Do not invent BUTTER endpoints.
- Do not SSH into production hosts based on model output.
- Do not publish a release or push to main without authorization.
- Ansible must use an explicit inventory and limit.

## Known uncertainties

Document, do not conceal:

- Hailo Whisper inference is unverified.
- AUDITUS is not deployed.
- Physical Mockingbird wake-word acceptance is outstanding.
- Physical audio acceptance is separate from simulated acceptance.
- Hermes and BUTTER contracts are not established.
- Weather household coordinates are operator-supplied and currently unset.
- Todoist, CalDAV, Gmail, Spotify, YouTube, and Home Assistant live accounts
  are awaiting credentials.
- Physical display, microphone, and household usability acceptance remain open.
