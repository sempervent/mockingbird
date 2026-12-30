# Providers

All inference providers are interchangeable. Selection is configuration, not
source-code change.

## Speech recognition

| Provider | Role |
| --- | --- |
| `mock` | Deterministic transcript for tests and demo mode; not a production recognizer |
| `openai-compatible` | `POST /v1/audio/transcriptions` multipart upload |
| `auditus` | Same contract, aimed at the future AUDITUS service |
| `faster-whisper` | Optional CPU reference; install the `cpu-stt` extra |

Confidence is included only when the provider supplies it.

## Language inference

| Provider | Role |
| --- | --- |
| `mock` | Deterministic reply; not a production language model |
| `ollama` | Native Ollama HTTP API |
| `openai-compatible` | Chat completions HTTP API |

Default persona:

> You are Mockingbird, the voice interface to Gamehendge. Speak naturally,
> concisely, and accurately. You do not invent infrastructure status, claim
> actions you have not performed, or execute unauthorized operations. When
> information is unavailable, say so.

Hidden reasoning, tool-call arguments, and protocol delimiters are stripped
before speech.

Migrating from `poster_nutbag.gamehendge` to a later Mac Studio requires only
`llm.base_url` and `llm.model` changes.

## Speech synthesis

| Provider | Role |
| --- | --- |
| `mock` | Silent deterministic WAV; not a production voice |
| `espeak` | eSpeak NG reference voice |
| `openai-compatible` / `http` | Remote TTS |

Kokoro and Piper were evaluated as later optional providers. They are not
installed on the Pi by default.

## Voice activity detection

| Provider | Role |
| --- | --- |
| `energy` | Lightweight default |
| `silero` | Optional; falls back to energy VAD if weights are absent |
| `mock` | Test double |

## Wake word

| Provider | Role |
| --- | --- |
| `disabled` | Default; use CLI, API, or push-to-talk |
| `mock` | Deterministic test trigger |
| `energy` | Loudness trigger; not lexical wake-word recognition |
| `openwakeword` | Optional `pyopen-wakeword` extra for an existing phrase |
| `sherpa-onnx` | Local keyword spotting for configured English phrases |

The default remains `disabled`. sherpa-onnx can be configured for
"Mockingbird" with a keyword file. Physical microphone acceptance is a
separate commissioning step. See [wakeword/index.md](wakeword/index.md).

## Fallbacks

Each of STT, LLM, and TTS may name a `fallback_provider`. Fallback is used only
after the primary provider fails.
