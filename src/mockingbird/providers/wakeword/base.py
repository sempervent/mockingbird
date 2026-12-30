"""Local wake and sound-trigger providers.

The energy provider is a loudness trigger. It is not lexical wake-word
recognition and must not be described as recognizing a spoken phrase.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.config import WakeWordConfig
from mockingbird.providers.types import ProviderHealth, WakeEvent
from mockingbird.providers.wakeword.sherpa import SherpaOnnxWakeWord

_OPENWAKEWORD_MODELS = {
    "okay nabu": "OKAY_NABU",
    "hey jarvis": "HEY_JARVIS",
    "hey mycroft": "HEY_MYCROFT",
    "alexa": "ALEXA",
    "hey rhasspy": "HEY_RHASSPY",
}


class DisabledWakeWord:
    name = "disabled"

    def process(self, frame: AudioBuffer) -> WakeEvent:
        return WakeEvent(detected=False)

    def reset(self) -> None:
        return None

    def close(self) -> None:
        return None

    def health(self) -> ProviderHealth:
        return ProviderHealth(self.name, True, "wake word disabled; use push-to-talk or CLI")


class MockWakeWord:
    name = "mock"

    def __init__(self, trigger_after: int = 1) -> None:
        self.trigger_after = trigger_after
        self._seen = 0

    def process(self, frame: AudioBuffer) -> WakeEvent:
        self._seen += 1
        detected = self._seen >= self.trigger_after
        return WakeEvent(
            detected=detected, phrase="mockingbird-test", confidence=1.0 if detected else 0.0
        )

    def reset(self) -> None:
        self._seen = 0

    def close(self) -> None:
        return None

    def health(self) -> ProviderHealth:
        return ProviderHealth(self.name, True, "mock wake word ready")


@dataclass
class EnergyWakeWord:
    name: str = "energy"
    threshold: float = 1800.0
    cooldown_seconds: float = 2.0
    _last_fire: float = 0.0

    def process(self, frame: AudioBuffer) -> WakeEvent:
        samples = frame.samples().astype(np.float64)
        rms = float(np.sqrt(np.mean(samples**2))) if samples.size else 0.0
        now = time.monotonic()
        if rms >= self.threshold and (now - self._last_fire) >= self.cooldown_seconds:
            self._last_fire = now
            return WakeEvent(
                detected=True, phrase="energy", confidence=min(1.0, rms / (self.threshold * 2))
            )
        return WakeEvent(detected=False, confidence=0.0)

    def reset(self) -> None:
        self._last_fire = 0.0

    def close(self) -> None:
        return None

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            self.name, True, "energy trigger ready; this is not a trained wake word"
        )


class OpenWakeWordProvider:
    name = "openwakeword"

    def __init__(self, config: WakeWordConfig) -> None:
        self.config = config
        self._engine = None
        self._features = None
        self._error = "pyopen-wakeword is not installed"
        self._last_fire = 0.0
        try:
            import importlib

            module = importlib.import_module("pyopen_wakeword")
            Model = module.Model
            OpenWakeWord = module.OpenWakeWord
            OpenWakeWordFeatures = module.OpenWakeWordFeatures

            model_key = _OPENWAKEWORD_MODELS.get(config.phrase.strip().lower(), "HEY_JARVIS")
            model = getattr(Model, model_key, None)
            if model is None:
                self._error = "requested openWakeWord model is unavailable"
            else:
                if hasattr(OpenWakeWordFeatures, "from_builtin"):
                    self._features = OpenWakeWordFeatures.from_builtin()
                else:
                    self._features = OpenWakeWordFeatures()
                self._engine = OpenWakeWord.from_builtin(model)
                self._error = ""
        except Exception as exc:
            self._error = str(exc)

    def process(self, frame: AudioBuffer) -> WakeEvent:
        if self._engine is None or self._features is None:
            return WakeEvent(detected=False, metadata={"error": self._error})
        detected = False
        confidence = 0.0
        try:
            for features in self._features.process_streaming(frame.pcm):
                for probability in self._engine.process_streaming(features):
                    confidence = max(confidence, float(probability))
                    if probability >= self.config.threshold:
                        detected = True
        except Exception as exc:
            return WakeEvent(detected=False, metadata={"error": str(exc)})
        now = time.monotonic()
        if detected and (now - self._last_fire) < self.config.cooldown_seconds:
            return WakeEvent(
                detected=False,
                phrase=self.config.phrase,
                confidence=confidence,
                metadata={"suppressed": "cooldown", "score_kind": "probability"},
            )
        if detected:
            self._last_fire = now
        phrase = self.config.phrase if detected else None
        return WakeEvent(
            detected=detected,
            phrase=phrase,
            confidence=confidence,
            metadata={"score_kind": "probability"},
        )

    def reset(self) -> None:
        self._last_fire = 0.0
        for engine in (self._features, self._engine):
            reset = getattr(engine, "reset", None)
            if callable(reset):
                reset()

    def close(self) -> None:
        for engine in (self._features, self._engine):
            closer = getattr(engine, "close", None)
            if callable(closer):
                closer()
        self._features = None
        self._engine = None

    def health(self) -> ProviderHealth:
        if self._engine is None:
            return ProviderHealth(self.name, False, self._error)
        return ProviderHealth(
            self.name,
            True,
            f"listening for existing phrase '{self.config.phrase}', not a custom Mockingbird model",
        )


WakeWordProvider = (
    DisabledWakeWord | MockWakeWord | EnergyWakeWord | OpenWakeWordProvider | SherpaOnnxWakeWord
)


def wakeword_enabled(config: WakeWordConfig) -> bool:
    return bool(config.enabled) and config.provider != "disabled"


def build_wakeword(config: WakeWordConfig) -> WakeWordProvider:
    if config.provider == "mock":
        return MockWakeWord()
    if config.provider == "energy":
        return EnergyWakeWord(
            threshold=config.energy_threshold, cooldown_seconds=config.cooldown_seconds
        )
    if config.provider in {"openwakeword", "pyopen-wakeword"}:
        return OpenWakeWordProvider(config)
    if config.provider in {"sherpa", "sherpa-onnx", "sherpa_onnx"}:
        return SherpaOnnxWakeWord(config)
    return DisabledWakeWord()
