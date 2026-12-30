"""sherpa-onnx keyword-spotting wake-word provider.

Detections are keyword hits from the upstream spotter. The engine does not
emit a calibrated probability; confidence is omitted unless a numeric score
is actually present.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.config import WakeWordConfig
from mockingbird.providers.types import ProviderHealth, WakeEvent

_ENCODER_FP32 = "encoder-epoch-12-avg-2-chunk-16-left-64.onnx"
_DECODER_FP32 = "decoder-epoch-12-avg-2-chunk-16-left-64.onnx"
_JOINER_FP32 = "joiner-epoch-12-avg-2-chunk-16-left-64.onnx"
_ENCODER_INT8 = "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"
_DECODER_INT8 = "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"
_JOINER_INT8 = "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"


def resolve_model_files(model_dir: Path, *, use_int8: bool) -> dict[str, Path]:
    tokens = model_dir / "tokens.txt"
    if use_int8:
        encoder = model_dir / _ENCODER_INT8
        decoder = model_dir / _DECODER_INT8
        joiner = model_dir / _JOINER_INT8
        if not (encoder.is_file() and decoder.is_file() and joiner.is_file()):
            encoder = model_dir / _ENCODER_FP32
            decoder = model_dir / _DECODER_FP32
            joiner = model_dir / _JOINER_FP32
    else:
        encoder = model_dir / _ENCODER_FP32
        decoder = model_dir / _DECODER_FP32
        joiner = model_dir / _JOINER_FP32
        if not (encoder.is_file() and decoder.is_file() and joiner.is_file()):
            encoder = model_dir / _ENCODER_INT8
            decoder = model_dir / _DECODER_INT8
            joiner = model_dir / _JOINER_INT8
    missing = [path.name for path in (tokens, encoder, decoder, joiner) if not path.is_file()]
    if missing:
        raise FileNotFoundError("missing model files: " + ", ".join(missing))
    return {
        "tokens": tokens,
        "encoder": encoder,
        "decoder": decoder,
        "joiner": joiner,
    }


class SherpaOnnxWakeWord:
    name = "sherpa-onnx"

    def __init__(self, config: WakeWordConfig) -> None:
        self.config = config
        self._spotter: Any = None
        self._stream: Any = None
        self._error = ""
        self._last_fire = 0.0
        self._last_score = 0.0
        self.model_id = "uninitialized"
        self._load()

    def _load(self) -> None:
        model_path = self.config.model_path
        if not model_path:
            self._error = "wakeword.model_path is required for sherpa-onnx"
            return
        model_dir = Path(model_path)
        if not model_dir.is_dir():
            self._error = f"model directory not found: {model_path}"
            return
        keywords = self.config.keywords_file
        if not keywords:
            self._error = "wakeword.keywords_file is required for sherpa-onnx"
            return
        keywords_path = Path(keywords)
        if not keywords_path.is_file():
            self._error = f"keywords file not found: {keywords}"
            return
        try:
            import importlib

            sherpa_onnx = importlib.import_module("sherpa_onnx")
        except Exception as exc:
            self._error = f"sherpa-onnx is not installed: {exc}"
            return
        try:
            files = resolve_model_files(model_dir, use_int8=self.config.use_int8)
            self._spotter = sherpa_onnx.KeywordSpotter(
                tokens=str(files["tokens"]),
                encoder=str(files["encoder"]),
                decoder=str(files["decoder"]),
                joiner=str(files["joiner"]),
                keywords_file=str(keywords_path),
                num_threads=max(1, self.config.num_threads),
                sample_rate=16000,
                keywords_score=self.config.keywords_score,
                keywords_threshold=self.config.threshold,
                num_trailing_blanks=self.config.num_trailing_blanks,
                provider="cpu",
            )
            self._stream = self._spotter.create_stream()
            self.model_id = f"{model_dir.name}:{keywords_path.name}"
            self._error = ""
        except Exception as exc:
            self._spotter = None
            self._stream = None
            self._error = str(exc)

    def process(self, frame: AudioBuffer) -> WakeEvent:
        if self._spotter is None or self._stream is None:
            return WakeEvent(
                detected=False,
                metadata={"error": self._error or "detector is not ready"},
            )
        if not frame.is_canonical():
            return WakeEvent(
                detected=False,
                metadata={"error": "wake-word frames must be 16 kHz mono 16-bit PCM"},
            )
        started = time.perf_counter()
        try:
            samples = frame.samples().astype(np.float32) / 32768.0
            self._stream.accept_waveform(frame.sample_rate, samples)
            keyword = ""
            while self._spotter.is_ready(self._stream):
                self._spotter.decode_stream(self._stream)
                result = self._spotter.get_result(self._stream)
                if result:
                    keyword = str(result)
                    self._spotter.reset_stream(self._stream)
                    break
        except Exception as exc:
            self._error = str(exc)
            return WakeEvent(detected=False, metadata={"error": str(exc)})
        latency = time.perf_counter() - started
        now = time.monotonic()
        cooled = (now - self._last_fire) >= self.config.cooldown_seconds
        detected = bool(keyword) and cooled
        if detected:
            self._last_fire = now
            self._last_score = 1.0
        elif keyword and not cooled:
            self._last_score = 1.0
            return WakeEvent(
                detected=False,
                phrase=keyword,
                confidence=None,
                metadata={
                    "suppressed": "cooldown",
                    "keyword": keyword,
                    "score_kind": "keyword_hit",
                    "latency_seconds": latency,
                    "threshold": self.config.threshold,
                    "keywords_score": self.config.keywords_score,
                },
            )
        else:
            self._last_score = 0.0
        return WakeEvent(
            detected=detected,
            phrase=keyword or None,
            confidence=None,
            metadata={
                "keyword": keyword or None,
                "score_kind": "keyword_hit",
                "latency_seconds": latency,
                "threshold": self.config.threshold,
                "keywords_score": self.config.keywords_score,
                "model_id": self.model_id,
            },
        )

    def reset(self) -> None:
        self._last_fire = 0.0
        self._last_score = 0.0
        if self._spotter is None:
            return
        self._stream = self._spotter.create_stream()

    def close(self) -> None:
        self._stream = None
        self._spotter = None

    def health(self) -> ProviderHealth:
        if self._spotter is None:
            return ProviderHealth(self.name, False, self._error or "sherpa-onnx is not ready")
        return ProviderHealth(
            self.name,
            True,
            f"local keyword spotter ready for '{self.config.phrase}' ({self.model_id})",
        )
