"""Bounded-cardinality application metrics."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, Info, generate_latest

from mockingbird import DISPLAY_VERSION
from mockingbird.runtime.state import ApplianceState

STATE_VALUES = {state.value: index for index, state in enumerate(ApplianceState)}


class Metrics:
    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self.wakeword_total = Counter(
            "mockingbird_wakeword_total",
            "Wake-word detections",
            ["provider", "outcome"],
            registry=self.registry,
        )
        self.wakeword_detections_total = Counter(
            "mockingbird_wakeword_detections_total",
            "Wake-word detection events",
            ["provider"],
            registry=self.registry,
        )
        self.wakeword_frames_total = Counter(
            "mockingbird_wakeword_frames_total",
            "Wake-word frames processed",
            ["provider"],
            registry=self.registry,
        )
        self.wakeword_errors_total = Counter(
            "mockingbird_wakeword_errors_total",
            "Wake-word detector errors",
            ["provider"],
            registry=self.registry,
        )
        self.wakeword_inference_duration = Histogram(
            "mockingbird_wakeword_inference_duration_seconds",
            "Wake-word inference latency",
            ["provider"],
            registry=self.registry,
        )
        self.wakeword_active = Gauge(
            "mockingbird_wakeword_active",
            "Wake-word detector currently processing audio",
            registry=self.registry,
        )
        self.wakeword_model_ready = Gauge(
            "mockingbird_wakeword_model_ready",
            "Wake-word model readiness",
            ["provider"],
            registry=self.registry,
        )
        self.wakeword_score = Gauge(
            "mockingbird_wakeword_score",
            "Last wake-word score or binary hit indicator",
            ["provider"],
            registry=self.registry,
        )
        self.wakeword_suppressed_total = Counter(
            "mockingbird_wakeword_suppressed_total",
            "Wake-word detections suppressed by mute, playback, or cooldown",
            ["reason"],
            registry=self.registry,
        )
        self.audio_buffer_duration = Gauge(
            "mockingbird_audio_buffer_duration_seconds",
            "Duration of audio held in the local pre-roll buffer",
            registry=self.registry,
        )
        self.transcription_total = Counter(
            "mockingbird_transcription_total",
            "Transcription attempts",
            ["provider", "outcome"],
            registry=self.registry,
        )
        self.transcription_duration = Histogram(
            "mockingbird_transcription_duration_seconds",
            "Transcription latency",
            ["provider"],
            registry=self.registry,
        )
        self.llm_requests_total = Counter(
            "mockingbird_llm_requests_total",
            "Language-model requests",
            ["provider", "outcome"],
            registry=self.registry,
        )
        self.llm_duration = Histogram(
            "mockingbird_llm_duration_seconds",
            "Language-model latency",
            ["provider"],
            registry=self.registry,
        )
        self.tts_requests_total = Counter(
            "mockingbird_tts_requests_total",
            "Speech synthesis requests",
            ["provider", "outcome"],
            registry=self.registry,
        )
        self.tts_duration = Histogram(
            "mockingbird_tts_duration_seconds",
            "Speech synthesis latency",
            ["provider"],
            registry=self.registry,
        )
        self.conversations_total = Counter(
            "mockingbird_conversations_total",
            "Completed conversations",
            ["outcome"],
            registry=self.registry,
        )
        self.conversation_duration = Histogram(
            "mockingbird_conversation_duration_seconds",
            "Conversation duration",
            registry=self.registry,
        )
        self.provider_up = Gauge(
            "mockingbird_provider_up",
            "Provider availability",
            ["kind", "provider"],
            registry=self.registry,
        )
        self.audio_errors_total = Counter(
            "mockingbird_audio_errors_total",
            "Audio capture or playback errors",
            ["operation"],
            registry=self.registry,
        )
        self.state = Gauge(
            "mockingbird_state",
            "Current appliance state as an integer enum",
            registry=self.registry,
        )
        self.queue_depth = Gauge(
            "mockingbird_queue_depth",
            "Internal queue depth",
            ["queue"],
            registry=self.registry,
        )
        self.notification_total = Counter(
            "mockingbird_notification_total",
            "Notification handling outcomes",
            ["priority", "outcome"],
            registry=self.registry,
        )
        self.runtime_info = Info(
            "mockingbird_runtime",
            "Runtime identity",
            registry=self.registry,
        )
        self.runtime_info.info({"version": DISPLAY_VERSION, "appliance": "mockingbird"})
        self.set_state(ApplianceState.STARTING)

    def set_state(self, state: ApplianceState) -> None:
        self.state.set(STATE_VALUES[state.value])

    def render(self) -> bytes:
        return generate_latest(self.registry)
