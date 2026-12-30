"""Energy-based VAD and optional Silero adapter."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.config import VadConfig
from mockingbird.providers.types import VadDecision


@dataclass
class EnergyVad:
    name: str = "energy"
    threshold: float = 400.0
    silence_seconds: float = 0.8
    min_speech_seconds: float = 0.25
    sample_rate: int = 16000
    _speech_started: bool = False
    _speech_seconds: float = 0.0
    _silence_seconds: float = 0.0
    history: list[float] = field(default_factory=list)

    def reset(self) -> None:
        self._speech_started = False
        self._speech_seconds = 0.0
        self._silence_seconds = 0.0
        self.history.clear()

    def process(self, frame: AudioBuffer) -> VadDecision:
        samples = frame.samples().astype(np.float64)
        rms = float(np.sqrt(np.mean(samples**2))) if samples.size else 0.0
        self.history.append(rms)
        duration = frame.duration_seconds
        speech = rms >= self.threshold
        if speech:
            self._speech_started = True
            self._speech_seconds += duration
            self._silence_seconds = 0.0
        elif self._speech_started:
            self._silence_seconds += duration
        ended = (
            self._speech_started
            and self._speech_seconds >= self.min_speech_seconds
            and self._silence_seconds >= self.silence_seconds
        )
        return VadDecision(speech=speech, ended=ended, rms=rms)


@dataclass
class MockVad(EnergyVad):
    name: str = "mock"

    def process(self, frame: AudioBuffer) -> VadDecision:
        decision = super().process(frame)
        return VadDecision(speech=True, ended=True, rms=decision.rms)


class SileroVad:
    name = "silero"

    def __init__(self, config: VadConfig) -> None:
        self.config = config
        self._fallback = EnergyVad(
            threshold=config.energy_threshold,
            silence_seconds=config.silence_seconds,
            min_speech_seconds=config.min_speech_seconds,
        )
        self._model = None
        try:
            import importlib

            importlib.import_module("onnxruntime")
        except Exception:
            self._model = None

    def reset(self) -> None:
        self._fallback.reset()

    def process(self, frame: AudioBuffer) -> VadDecision:
        # Silero weights are optional; energy VAD remains the reliable baseline.
        return self._fallback.process(frame)


def build_vad(config: VadConfig) -> EnergyVad | SileroVad | MockVad:
    if config.provider == "mock":
        return MockVad(
            threshold=config.energy_threshold,
            silence_seconds=config.silence_seconds,
            min_speech_seconds=config.min_speech_seconds,
        )
    if config.provider == "silero":
        return SileroVad(config)
    return EnergyVad(
        threshold=config.energy_threshold,
        silence_seconds=config.silence_seconds,
        min_speech_seconds=config.min_speech_seconds,
    )
