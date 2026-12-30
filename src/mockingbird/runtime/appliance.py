"""Asynchronous appliance runtime."""

from __future__ import annotations

import asyncio
import contextlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from mockingbird.audio.analysis import analyze
from mockingbird.audio.buffer import AudioBuffer, concat_buffers
from mockingbird.audio.capture import AlsaCapture, CaptureAdapter, build_capture
from mockingbird.audio.devices import list_devices
from mockingbird.audio.playback import PlaybackAdapter, build_playback
from mockingbird.audio.ring import FrameAssembler, RingBuffer
from mockingbird.audio.wav import decode_wav_bytes, tone
from mockingbird.cancel import CancelToken
from mockingbird.config import Settings
from mockingbird.conversation.authorization import (
    reject_unauthorized_action,
    spoken_yes_is_insufficient,
)
from mockingbird.conversation.intent import parse_intent
from mockingbird.conversation.session import ConversationSession
from mockingbird.errors import (
    AudioError,
    AuthorizationError,
    CancellationError,
    MockingbirdError,
    ProviderError,
)
from mockingbird.events.bus import EventBus
from mockingbird.events.notifications import NotificationManager
from mockingbird.events.schema import NotificationEvent
from mockingbird.household.runtime import HouseholdRuntime
from mockingbird.integrations.answers import speak_intent
from mockingbird.integrations.butter import ButterClient, MockButterClient
from mockingbird.integrations.prometheus import MockPrometheusClient, PrometheusClient
from mockingbird.interaction.intents import parse_llm_proposal
from mockingbird.logging import get_logger, log_event
from mockingbird.metrics.registry import Metrics
from mockingbird.providers.registry import ProviderRegistry, build_registry
from mockingbird.providers.types import ChatResult, TranscriptionResult
from mockingbird.providers.wakeword.base import wakeword_enabled
from mockingbird.runtime.state import ApplianceState, StateMachine

LOGGER = get_logger("runtime")


@dataclass
class RuntimeSnapshot:
    state: str
    muted: bool
    transcript: str
    response: str
    audio_rms: float
    providers: dict[str, Any]
    conversation_active: bool
    last_error: str | None
    demo_mode: bool
    notifications: int
    listening: bool = False
    wake_status: str = "disabled"
    updated_at: float = field(default_factory=time.time)


class Appliance:
    def __init__(
        self,
        settings: Settings,
        *,
        registry: ProviderRegistry | None = None,
        capture: CaptureAdapter | None = None,
        playback: PlaybackAdapter | None = None,
        metrics: Metrics | None = None,
        prometheus: PrometheusClient | MockPrometheusClient | None = None,
    ) -> None:
        self.settings = settings
        self.registry = registry or build_registry(settings)
        self.capture = capture or build_capture(settings.audio)
        self.playback = playback or build_playback(settings.audio)
        self.metrics = metrics or Metrics()
        self.bus = EventBus()
        self.notifications = NotificationManager(settings.notifications)
        self.machine = StateMachine()
        self.session = ConversationSession(
            settings.llm.system_prompt,
            max_turns=settings.llm.max_history_turns,
        )
        if prometheus is not None:
            self.prometheus = prometheus
        elif settings.monitoring.enabled:
            self.prometheus = PrometheusClient(settings.monitoring)
        else:
            self.prometheus = MockPrometheusClient()
        self.butter = (
            MockButterClient() if settings.runtime.demo_mode else ButterClient(settings.butter)
        )
        self.household = HouseholdRuntime(settings, self.prometheus, llm=self.registry.llm)
        self.muted = False
        self.cancel = CancelToken()
        self._lock = asyncio.Lock()
        self._stop = asyncio.Event()
        self.transcript = ""
        self.response = ""
        self.audio_rms = 0.0
        self.last_error: str | None = None
        self.provider_status: dict[str, Any] = {}
        self.history: list[dict[str, str]] = []
        self._idle_task: asyncio.Task[None] | None = None
        self.listening_indicator = False
        self.wake_status = "disabled"
        self._ring = RingBuffer(settings.wakeword.buffer_seconds)
        frame_bytes = max(
            2,
            int(settings.audio.sample_rate * settings.wakeword.detector_frame_ms / 1000.0) * 2,
        )
        self._assembler = FrameAssembler(frame_bytes)
        self._suppress_until = 0.0
        self._preroll: AudioBuffer | None = None
        self._keep_capture = False

    @property
    def state(self) -> ApplianceState:
        return self.machine.state

    def snapshot(self) -> RuntimeSnapshot:
        return RuntimeSnapshot(
            state=self.state.value,
            muted=self.muted,
            transcript=self.transcript,
            response=self.response,
            audio_rms=self.audio_rms,
            providers=self.provider_status,
            conversation_active=self.state
            in {
                ApplianceState.LISTENING,
                ApplianceState.TRANSCRIBING,
                ApplianceState.THINKING,
                ApplianceState.SPEAKING,
            },
            last_error=self.last_error,
            demo_mode=self.settings.runtime.demo_mode,
            notifications=self.notifications.depth(),
            listening=self.listening_indicator,
            wake_status=self.wake_status,
        )

    async def start(self) -> None:
        self._transition(ApplianceState.STARTING)
        await self.refresh_health()
        mandatory_down = [
            name
            for name, status in self.provider_status.items()
            if name in {"stt", "llm", "tts"} and not status.get("available")
        ]
        if mandatory_down:
            self.last_error = "unavailable providers: " + ", ".join(mandatory_down)
            self._transition(ApplianceState.DEGRADED)
        else:
            self._transition(ApplianceState.IDLE)
        await self.household.start()
        if self.muted:
            self.wake_status = "muted"
        elif not wakeword_enabled(self.settings.wakeword):
            self.wake_status = "disabled"
        elif not self.provider_status.get("wakeword", {}).get("available", False):
            self.wake_status = "error"
        else:
            self.wake_status = "listening"
        log_event(LOGGER, "runtime_started", outcome=self.state.value)

    async def stop(self) -> None:
        if self.state != ApplianceState.STOPPING and self.machine.can_transition(
            ApplianceState.STOPPING
        ):
            self._transition(ApplianceState.STOPPING)
        self._stop.set()
        self.cancel.cancel()
        if self._idle_task is not None:
            self._idle_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._idle_task
            self._idle_task = None
        await self.playback.stop()
        await self.capture.close()
        self._ring.clear()
        self._assembler.clear()
        closer = getattr(self.registry.wakeword, "close", None)
        if callable(closer):
            closer()
        self.wake_status = "disabled"
        self.metrics.wakeword_active.set(0)
        await self.registry.aclose()
        closer = getattr(self.prometheus, "aclose", None)
        if closer is not None:
            await closer()
        await self.household.stop()
        log_event(LOGGER, "runtime_stopped", outcome="ok")

    async def refresh_health(self) -> dict[str, Any]:
        status: dict[str, Any] = {}
        for kind, provider in (
            ("stt", self.registry.stt),
            ("llm", self.registry.llm),
            ("tts", self.registry.tts),
            ("wakeword", self.registry.wakeword),
        ):
            health = provider.health()
            if asyncio.iscoroutine(health):
                health = await health
            status[kind] = {
                "provider": health.name,
                "available": health.available,
                "detail": health.detail,
            }
            self.metrics.provider_up.labels(kind=kind, provider=health.name).set(
                1 if health.available else 0
            )
            if kind == "wakeword":
                self.metrics.wakeword_model_ready.labels(provider=health.name).set(
                    1 if health.available else 0
                )
        prometheus_up = await self.prometheus.health()
        monitoring_name = (
            "mock" if isinstance(self.prometheus, MockPrometheusClient) else "prometheus"
        )
        if monitoring_name == "mock":
            detail = "simulated telemetry" if prometheus_up else "simulated telemetry unavailable"
        else:
            detail = "ready" if prometheus_up else "unavailable"
        status["prometheus"] = {
            "provider": monitoring_name,
            "available": prometheus_up,
            "detail": detail,
        }
        self.metrics.provider_up.labels(kind="monitoring", provider=monitoring_name).set(
            1 if prometheus_up else 0
        )
        self.provider_status = status
        return status

    def mute(self) -> None:
        self.muted = True
        self._ring.clear()
        self._assembler.clear()
        self._preroll = None
        self.wake_status = "muted"
        self.metrics.wakeword_active.set(0)
        self.metrics.audio_buffer_duration.set(0)
        if self.machine.can_transition(ApplianceState.MUTED):
            self._transition(ApplianceState.MUTED)
        log_event(LOGGER, "microphone_muted", outcome="ok")

    def unmute(self) -> None:
        self.muted = False
        if self.state == ApplianceState.MUTED:
            self._transition(ApplianceState.IDLE)
        log_event(LOGGER, "microphone_unmuted", outcome="ok")

    async def interrupt(self) -> None:
        self.cancel.cancel()
        await self.playback.stop()
        if self.machine.can_transition(ApplianceState.INTERRUPTED):
            self._transition(ApplianceState.INTERRUPTED)
            self._transition(ApplianceState.IDLE)
        self.cancel = CancelToken()
        log_event(LOGGER, "interrupted", outcome="ok")

    async def run_conversation(
        self,
        *,
        wav_path: Path | None = None,
        trigger: str = "cli",
        preroll: AudioBuffer | None = None,
    ) -> RuntimeSnapshot:
        if self.muted:
            raise AudioError("microphone is muted")
        if self._lock.locked():
            raise MockingbirdError("a conversation is already active")
        async with self._lock:
            correlation = uuid4().hex[:12]
            self.cancel = CancelToken()
            capture = (
                build_capture(self.settings.audio, wav_path=wav_path) if wav_path else self.capture
            )
            try:
                await asyncio.wait_for(
                    self._run_conversation_body(
                        capture,
                        trigger,
                        correlation,
                        preroll=preroll,
                        from_file=wav_path is not None,
                    ),
                    timeout=self.settings.runtime.conversation_timeout_seconds,
                )
            except TimeoutError:
                self.last_error = "conversation timed out"
                self.metrics.conversations_total.labels(outcome="timeout").inc()
                await self._degrade_and_recover("conversation timed out")
            finally:
                self.listening_indicator = False
                self.metrics.queue_depth.labels(queue="notifications").set(
                    self.notifications.depth()
                )
            return self.snapshot()

    async def _run_conversation_body(
        self,
        capture: CaptureAdapter,
        trigger: str,
        correlation: str,
        preroll: AudioBuffer | None = None,
        from_file: bool = False,
    ) -> None:
        started = time.perf_counter()
        try:
            if self.state == ApplianceState.DEGRADED:
                self._transition(ApplianceState.IDLE)
            if self.state == ApplianceState.STARTING:
                await self.start()
            if self.state == ApplianceState.MUTED:
                raise AudioError("microphone is muted")
            self._transition(ApplianceState.LISTENING)
            self.listening_indicator = True
            self.wake_status = "recording"
            log_event(LOGGER, "listen_started", correlation_id=correlation, trigger=trigger)
            if trigger in {"wakeword", "ptt"}:
                await self._play_listen_indicator()
            keep_stream = bool(self._keep_capture and capture.stream_active and not from_file)
            if isinstance(capture, AlsaCapture) or keep_stream:
                audio = await capture.record_utterance(
                    max_seconds=self.settings.audio.max_utterance_seconds,
                    vad=self.registry.vad,
                    capture_timeout_seconds=self.settings.audio.capture_timeout_seconds,
                    frame_ms=self.settings.vad.frame_ms,
                    cancel=self.cancel,
                    preroll=preroll,
                    keep_stream=keep_stream,
                )
            else:
                audio = await capture.record(
                    max_seconds=self.settings.audio.max_utterance_seconds,
                    cancel=self.cancel,
                )
                if preroll is not None and preroll.pcm:
                    audio = concat_buffers([preroll, audio])
            stats = analyze(
                audio,
                silence_rms_threshold=self.settings.audio.silence_rms_threshold,
                clipping_peak_threshold=self.settings.audio.clipping_peak_threshold,
            )
            self.audio_rms = stats.rms
            self._transition(ApplianceState.TRANSCRIBING)
            transcription = await self._transcribe(audio)
            self.transcript = transcription.text
            if parse_intent(transcription.text) is None:
                self.session.add_user(transcription.text)
            self._transition(ApplianceState.THINKING)
            reply = await self._think(transcription.text)
            self.response = reply
            if self.settings.privacy.retain_conversations:
                self.history.append({"user": transcription.text, "assistant": reply})
            self.session.add_assistant(reply)
            await self._speak(reply)
            self._transition(ApplianceState.IDLE)
            duration = time.perf_counter() - started
            self.metrics.conversations_total.labels(outcome="ok").inc()
            self.metrics.conversation_duration.observe(duration)
            log_event(
                LOGGER,
                "conversation_complete",
                correlation_id=correlation,
                duration_ms=duration * 1000,
                outcome="ok",
            )
        except CancellationError:
            self.metrics.conversations_total.labels(outcome="cancelled").inc()
            if self.machine.can_transition(ApplianceState.INTERRUPTED):
                self._transition(ApplianceState.INTERRUPTED)
            if self.machine.can_transition(ApplianceState.IDLE):
                self._transition(ApplianceState.IDLE)
        except (ProviderError, AudioError, AuthorizationError) as exc:
            self.last_error = str(exc)
            self.metrics.conversations_total.labels(outcome="error").inc()
            log_event(LOGGER, "conversation_failed", outcome="error", error=str(exc))
            await self._degrade_and_recover(str(exc))
        finally:
            self._keep_capture = False
            self._preroll = None
            self.metrics.queue_depth.labels(queue="notifications").set(self.notifications.depth())

    async def simulate(self) -> RuntimeSnapshot:
        return await self.run_conversation(trigger="simulate")

    async def speak_text(self, text: str) -> None:
        reject_unauthorized_action(text)
        if self.state == ApplianceState.STARTING:
            await self.start()
        if (
            self.state == ApplianceState.DEGRADED
            and self.machine.can_transition(ApplianceState.SPEAKING)
        ) or self.state == ApplianceState.IDLE:
            self._transition(ApplianceState.SPEAKING)
        await self._play_speech(text)
        if self.state == ApplianceState.SPEAKING:
            self._transition(ApplianceState.IDLE)

    async def handle_notification(self, event: NotificationEvent) -> bool:
        accepted = self.notifications.submit(event)
        if accepted:
            self.household.record_notification(event)
        self.metrics.notification_total.labels(
            priority=event.priority,
            outcome="accepted" if accepted else "suppressed",
        ).inc()
        if not accepted:
            return False
        ready = self.notifications.pop_ready(
            conversation_active=self.snapshot().conversation_active
        )
        if ready is None:
            return True
        announcement = f"{ready.title}. {ready.message}"
        await self.speak_text(announcement)
        return True

    async def chat_text(self, text: str) -> str:
        if spoken_yes_is_insufficient(text) and not self.household.context.pending_capability:
            return "Spoken confirmation is not sufficient authorization."
        if self.state == ApplianceState.STARTING:
            await self.start()
        self.session.add_user(text)
        reply = await self._think(text)
        self.session.add_assistant(reply)
        self.transcript = text
        self.response = reply
        return reply

    async def _transcribe(self, audio: AudioBuffer) -> TranscriptionResult:
        provider = self.registry.stt
        started = time.perf_counter()
        try:
            result = await provider.transcribe(
                audio,
                language=self.settings.stt.language,
                cancel=self.cancel,
            )
            self.metrics.transcription_total.labels(provider=result.provider, outcome="ok").inc()
            self.metrics.transcription_duration.labels(provider=result.provider).observe(
                time.perf_counter() - started
            )
            return result
        except ProviderError:
            self.metrics.transcription_total.labels(
                provider=getattr(provider, "name", "unknown"),
                outcome="error",
            ).inc()
            fallback = self.registry.stt_fallback
            if fallback is None:
                raise
            return await fallback.transcribe(
                audio,
                language=self.settings.stt.language,
                cancel=self.cancel,
            )

    async def _think(self, text: str) -> str:
        intent = parse_intent(text)
        if intent is not None:
            return await self._answer_intent(intent)
        household = await self.household.handle_text(text, source="conversation")
        if household.get("handled"):
            return str(household.get("spoken") or "Done.")
        messages = self.session.history_for_model()
        provider = self.registry.llm
        started = time.perf_counter()
        try:
            result: ChatResult = await provider.complete(messages, cancel=self.cancel)
            self.metrics.llm_requests_total.labels(provider=result.provider, outcome="ok").inc()
            self.metrics.llm_duration.labels(provider=result.provider).observe(
                time.perf_counter() - started
            )
            if parse_llm_proposal(result.text) is not None:
                return "I cannot carry out that request."
            return result.text
        except ProviderError:
            self.metrics.llm_requests_total.labels(
                provider=getattr(provider, "name", "unknown"),
                outcome="error",
            ).inc()
            fallback = self.registry.llm_fallback
            if fallback is None:
                raise
            result = await fallback.complete(messages, cancel=self.cancel)
            if parse_llm_proposal(result.text) is not None:
                return "I cannot carry out that request."
            return result.text

    async def _answer_intent(self, intent: Any) -> str:
        if intent.name == "provider_reachability":
            await self.refresh_health()
            parts = []
            for kind in ("stt", "llm", "tts"):
                info = self.provider_status.get(kind, {})
                state = "reachable" if info.get("available") else "unavailable"
                parts.append(f"{kind} is {state}")
            return "Provider status: " + "; ".join(parts) + "."
        query_name = {
            "cluster_health": "up_nodes",
            "offline_hosts": "up_nodes",
            "host_online": "up_host",
            "memory": "memory_available",
            "cpu": "cpu_idle",
            "storage": "filesystem_avail",
        }[intent.name]
        try:
            result = await self.prometheus.query(query_name, intent.host)
        except ProviderError:
            return "I cannot reach Gamehendge telemetry right now."
        spoken = speak_intent(intent, result)
        if result.detail == "mock" or self.settings.runtime.demo_mode:
            return "Simulated telemetry: " + spoken
        return spoken

    async def _speak(self, text: str) -> None:
        self._transition(ApplianceState.SPEAKING)
        await self._play_speech(text)

    async def _play_speech(self, text: str) -> None:
        provider = self.registry.tts
        started = time.perf_counter()
        try:
            speech = await provider.synthesize(text, cancel=self.cancel)
            self.metrics.tts_requests_total.labels(provider=speech.provider, outcome="ok").inc()
            self.metrics.tts_duration.labels(provider=speech.provider).observe(
                time.perf_counter() - started
            )
        except ProviderError:
            self.metrics.tts_requests_total.labels(
                provider=getattr(provider, "name", "unknown"),
                outcome="error",
            ).inc()
            fallback = self.registry.tts_fallback
            if fallback is None:
                raise
            speech = await fallback.synthesize(text, cancel=self.cancel)
        buffer = decode_wav_bytes(speech.pcm_wav)
        try:
            await self.playback.play(buffer, cancel=self.cancel)
        except AudioError:
            self.metrics.audio_errors_total.labels(operation="playback").inc()
            raise
        except OSError as exc:
            self.metrics.audio_errors_total.labels(operation="playback").inc()
            raise AudioError(f"playback device is unavailable: {exc}") from exc
        cooldown = self.settings.wakeword.post_playback_cooldown_ms / 1000.0
        self._suppress_until = time.monotonic() + cooldown
        reset = getattr(self.registry.wakeword, "reset", None)
        if callable(reset):
            reset()
        self._ring.clear()
        self._assembler.clear()

    async def _degrade_and_recover(self, reason: str) -> None:
        self.last_error = reason
        if self.machine.can_transition(ApplianceState.DEGRADED):
            self._transition(ApplianceState.DEGRADED)
        await self.refresh_health()
        if self.machine.can_transition(ApplianceState.IDLE) and not self.muted:
            self._transition(ApplianceState.IDLE)

    def _transition(self, target: ApplianceState) -> None:
        self.machine.transition(target)
        self.metrics.set_state(self.machine.state)
        log_event(LOGGER, "state_transition", state=self.machine.state.value)

    async def start_idle_loop(self) -> None:
        if self._idle_task is None or self._idle_task.done():
            self._idle_task = asyncio.create_task(self._idle_loop())

    async def _idle_loop(self) -> None:
        while not self._stop.is_set():
            try:
                await self._drain_notifications()
                if self.muted:
                    if self.capture.stream_active:
                        await self.capture.close()
                    self._ring.clear()
                    self._assembler.clear()
                    self.wake_status = "muted"
                    self.metrics.wakeword_active.set(0)
                    self.metrics.audio_buffer_duration.set(0)
                    await asyncio.sleep(0.05)
                    continue
                if (
                    self._lock.locked()
                    or not self.settings.runtime.idle_listen
                    or not wakeword_enabled(self.settings.wakeword)
                    or self.state not in {ApplianceState.IDLE, ApplianceState.DEGRADED}
                ):
                    self.metrics.wakeword_active.set(0)
                    if not wakeword_enabled(self.settings.wakeword):
                        self.wake_status = "disabled"
                    elif self.state == ApplianceState.LISTENING:
                        self.wake_status = "recording"
                    else:
                        self.wake_status = "suppressed"
                    await asyncio.sleep(0.05)
                    continue
                if not self.capture.stream_active:
                    await self.capture.start_stream(frame_ms=self.settings.vad.frame_ms)
                frame = await self.capture.read_frame(frame_ms=self.settings.vad.frame_ms)
                self._ring.push(frame.pcm)
                self.metrics.audio_buffer_duration.set(self._ring.duration_seconds)
                stats = analyze(
                    frame,
                    silence_rms_threshold=self.settings.audio.silence_rms_threshold,
                    clipping_peak_threshold=self.settings.audio.clipping_peak_threshold,
                )
                self.audio_rms = stats.rms
                suppressed_reason = self._suppression_reason()
                if suppressed_reason is not None:
                    self.wake_status = "suppressed"
                    self.metrics.wakeword_active.set(0)
                    self.metrics.wakeword_suppressed_total.labels(reason=suppressed_reason).inc()
                    continue
                self.wake_status = "listening"
                self.metrics.wakeword_active.set(1)
                detected_event = None
                for chunk in self._assembler.push(frame.pcm):
                    detector_frame = AudioBuffer(pcm=chunk, sample_rate=frame.sample_rate)
                    started = time.perf_counter()
                    event = self.registry.wakeword.process(detector_frame)
                    self.metrics.wakeword_frames_total.labels(
                        provider=self.registry.wakeword.name
                    ).inc()
                    self.metrics.wakeword_inference_duration.labels(
                        provider=self.registry.wakeword.name
                    ).observe(time.perf_counter() - started)
                    score = event.confidence
                    if score is None:
                        score = 1.0 if event.detected else 0.0
                    self.metrics.wakeword_score.labels(provider=self.registry.wakeword.name).set(
                        float(score)
                    )
                    if event.metadata.get("error"):
                        self.metrics.wakeword_errors_total.labels(
                            provider=self.registry.wakeword.name
                        ).inc()
                        self.wake_status = "error"
                    if event.metadata.get("suppressed"):
                        self.metrics.wakeword_suppressed_total.labels(reason="cooldown").inc()
                    if event.detected:
                        detected_event = event
                        break
                if detected_event is None:
                    continue
                self.wake_status = "detected"
                self.metrics.wakeword_total.labels(
                    provider=self.registry.wakeword.name,
                    outcome="detected",
                ).inc()
                self.metrics.wakeword_detections_total.labels(
                    provider=self.registry.wakeword.name
                ).inc()
                log_event(
                    LOGGER,
                    "wakeword_detected",
                    provider=self.registry.wakeword.name,
                    outcome="detected",
                )
                preroll = self._ring.tail(self.settings.wakeword.preroll_ms)
                self._preroll = preroll
                self._keep_capture = True
                reset = getattr(self.registry.wakeword, "reset", None)
                if callable(reset):
                    reset()
                self._suppress_until = time.monotonic() + self.settings.wakeword.cooldown_seconds
                await self.run_conversation(trigger="wakeword", preroll=preroll)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.last_error = str(exc)
                self.wake_status = "error"
                self.metrics.wakeword_errors_total.labels(
                    provider=self.registry.wakeword.name
                ).inc()
                log_event(LOGGER, "idle_loop_error", outcome="error", error=str(exc))
                await asyncio.sleep(0.5)

    def _suppression_reason(self) -> str | None:
        if self.muted:
            return "mute"
        if self.settings.runtime.half_duplex and self.playback.playing:
            return "playback"
        if time.monotonic() < self._suppress_until:
            return "cooldown"
        if self.state not in {ApplianceState.IDLE, ApplianceState.DEGRADED}:
            return "state"
        return None

    async def _drain_notifications(self) -> None:
        if self.snapshot().conversation_active or self._lock.locked():
            return
        ready = self.notifications.pop_ready(conversation_active=False)
        if ready is None:
            return
        await self.speak_text(f"{ready.title}. {ready.message}")

    async def _play_listen_indicator(self) -> None:
        beep = tone(0.08, frequency=880.0, amplitude=2500)
        try:
            await self.playback.play(beep, cancel=self.cancel)
        except (AudioError, OSError):
            self.metrics.audio_errors_total.labels(operation="indicator").inc()

    def history_view(self) -> dict[str, object]:
        if not self.settings.privacy.retain_conversations:
            return {
                "enabled": False,
                "items": [],
                "detail": "Conversation retention is disabled.",
            }
        return {"enabled": True, "items": list(self.history), "detail": "retained"}

    async def operations_view(self) -> dict[str, object]:
        try:
            result = await self.prometheus.query("up_nodes")
        except ProviderError:
            return {
                "available": False,
                "stale": False,
                "hosts": [],
                "detail": "Gamehendge telemetry is unavailable.",
            }
        hosts = [
            {
                "host": sample.get("metric", {}).get("host", "unknown"),
                "up": sample.get("value") == "1",
            }
            for sample in result.samples
        ]
        return {
            "available": result.available,
            "stale": result.stale,
            "hosts": hosts,
            "detail": result.detail,
        }

    async def errands_view(self) -> dict[str, object]:
        observation = await self.butter.observe()
        return {
            "available": observation.available,
            "summary": observation.summary,
            "errands": list(observation.errands),
        }

    def notifications_view(self) -> dict[str, object]:
        return {
            "queued": self.notifications.depth(),
            "recent": [
                {
                    "source": event.source,
                    "type": event.type,
                    "title": event.title,
                    "priority": event.priority,
                }
                for event in self.notifications.recent
            ],
        }

    def audio_view(self) -> dict[str, object]:
        return {
            "backend": self.settings.audio.backend,
            "capture_device": self.settings.audio.capture_device,
            "playback_device": self.settings.audio.playback_device,
            "capture": [
                {"identifier": device.identifier, "name": device.name, "backend": device.backend}
                for device in list_devices("capture")
            ],
            "playback": [
                {"identifier": device.identifier, "name": device.name, "backend": device.backend}
                for device in list_devices("playback")
            ],
        }

    def diagnostics_view(self) -> dict[str, object]:
        redacted = self.settings.redacted_dict()
        return {
            "config": redacted,
            "providers": self.provider_status,
            "state": self.state.value,
        }
