# Configuration

Precedence, lowest to highest:

```text
defaults < configuration file < environment variables < CLI arguments
```

Environment variables use the `MOCKINGBIRD_` prefix and `__` for nesting:

```bash
MOCKINGBIRD_LLM__MODEL=qwen2.5:7b
MOCKINGBIRD_CONFIG=/etc/mockingbird/mockingbird.toml
```

Secrets may be supplied as environment values or files:

- `stt.api_key` / `stt.api_key_file`
- `llm.api_key` / `llm.api_key_file`
- `tts.api_key` / `tts.api_key_file`
- `server.admin_token` / `server.admin_token_file`
- `server.read_token` / `server.read_token_file`
- `todoist.token` / `todoist.token_file`
- `calendar.password_file`
- `email.token_file`
- `spotify.token_file`
- `youtube.api_key_file`
- `homeassistant.token_file`

Weather coordinates are operator-supplied. Do not invent them. See
[integrations/weather.md](integrations/weather.md).

## Mock configuration

`config/mockingbird.mock.toml` needs no network services or physical audio.

## Gamehendge example

`config/mockingbird.example.toml` selects AUDITUS, Ollama, and eSpeak NG.
AUDITUS is not assumed to exist. If it is down, Mockingbird reports the STT
provider as unavailable.

## Bind address

The default bind is `127.0.0.1:8080`. A non-localhost bind requires
`server.lan_exposure = true` and authentication tokens.

## Wake word

The default provider is `disabled` and `enabled` is false. Optional fields
include `model_path`, `keywords_file`, `threshold`, `keywords_score`,
`cooldown_seconds`, `preroll_ms`, `post_playback_cooldown_ms`,
`num_trailing_blanks`, and `eval_trailing_silence_ms`.

## Privacy defaults

```toml
[privacy]
retain_audio = false
retain_transcripts = false
retain_conversations = false
```
