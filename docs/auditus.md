# AUDITUS service contract

AUDITUS is a separately deployable speech-recognition service. This repository
contains a client adapter only. It does not implement a Hailo service.

Proposed endpoint:

```text
http://pi-ai.gamehendge:8001
```

## Transcription

```text
POST /v1/audio/transcriptions
Content-Type: multipart/form-data
```

Fields:

- `file`: WAV audio, preferably 16-bit 16 kHz mono
- `model`: for example `whisper-base`
- `language`: for example `en`

Successful JSON body:

```json
{
  "text": "How is Gamehendge doing?",
  "language": "en",
  "duration": 1.2,
  "model": "whisper-base"
}
```

Optional fields: `segments`, `confidence`. Clients must not invent confidence
when it is absent.

## Health

```text
GET /v1/models
```

or an equivalent readiness endpoint. Mockingbird currently probes
`GET {base_url}/models`.

## Failure behavior

If AUDITUS is down, Mockingbird reports the STT provider as unavailable. It
does not fabricate a transcript.

## Non-goals for this repository

- Installing HailoRT on Mockingbird
- Shipping the Whisper HEF
- Claiming accelerator success without a real inference on `pi-ai`
