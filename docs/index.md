# Mockingbird

Mockingbird is a self-hosted, voice-first ambient interface to Gamehendge.

It is a persistent sensory and conversational appliance. It is not an operating
system, a language model, or a general-purpose autonomous execution agent.

Mockingbird is a voice-first household information and control center. The
ambient display is useful when nobody is speaking. Local shopping lists,
chores, reminders, and notifications work without internet connectivity.

The first conversational loop remains:

```text
WAKE → LISTEN → TRANSCRIBE → THINK → SPEAK → IDLE
```

Inference providers are replaceable. The appliance can run entirely with mock
providers, without a microphone, speakers, GPU, Hailo, or network services.

## What Mockingbird is not

- It is not the intelligence.
- It does not execute commands suggested by a language model.
- It does not treat a wake word or spoken "yes" as identity.
- It does not stream ambient audio to a remote service by default.
- It does not require Kubernetes or a public cloud.

## Current milestone

`0.1.0-alpha.1` is a software milestone. Physical appliance acceptance is
separate and requires operator commissioning on the Raspberry Pi.

The mock pipeline is simulated and verified. Physical audio, AUDITUS, Hailo,
and physical wake-word acceptance remain outstanding. Local sherpa-onnx
keyword spotting is documented in [wakeword/index.md](wakeword/index.md).
Household capabilities, presentation, and integrations are documented under
Architecture, Household applications, and Integrations.

See [hardware.md](hardware.md), [commissioning.md](commissioning.md), and
[roadmap.md](roadmap.md).
