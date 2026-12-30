# Observability

## Endpoints

| Path | Meaning |
| --- | --- |
| `GET /healthz` | Process is alive |
| `GET /readyz` | Mandatory conversation providers are available |
| `GET /metrics` | Prometheus exposition |
| `GET /api/v1/status` | Runtime snapshot |

Health and readiness are distinct. A running process with an unavailable STT
provider can be healthy and not ready to listen.

## Metrics

- `mockingbird_wakeword_total`
- `mockingbird_wakeword_detections_total`
- `mockingbird_wakeword_frames_total`
- `mockingbird_wakeword_errors_total`
- `mockingbird_wakeword_inference_duration_seconds`
- `mockingbird_wakeword_active`
- `mockingbird_wakeword_model_ready`
- `mockingbird_wakeword_score`
- `mockingbird_wakeword_suppressed_total`
- `mockingbird_audio_buffer_duration_seconds`
- `mockingbird_transcription_total`
- `mockingbird_transcription_duration_seconds`
- `mockingbird_llm_requests_total`
- `mockingbird_llm_duration_seconds`
- `mockingbird_tts_requests_total`
- `mockingbird_tts_duration_seconds`
- `mockingbird_conversations_total`
- `mockingbird_conversation_duration_seconds`
- `mockingbird_provider_up`
- `mockingbird_audio_errors_total`
- `mockingbird_state`
- `mockingbird_queue_depth`
- `mockingbird_notification_total`
- `mockingbird_runtime_info`

Labels are bounded. Transcript text, conversation IDs, prompts, and user
strings are never used as labels.

## Logs

Structured logs include timestamp, severity, component, event, correlation
identifier, duration, provider, and outcome. Secrets, raw audio, and
transcripts are omitted by default.

## Prometheus

Example scrape and recording-rule files live in `deploy/prometheus/`. Do not
modify Bertha's production Prometheus configuration from this repository.

A draft Grafana dashboard is included at
`deploy/prometheus/grafana-dashboard.json`.
