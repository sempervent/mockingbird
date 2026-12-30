from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.audio.ring import FrameAssembler, RingBuffer
from mockingbird.audio.wav import silence, tone, write_wav
from mockingbird.cli import main
from mockingbird.config import ConfigurationError, WakeWordConfig, load_settings, mock_settings
from mockingbird.metrics.registry import Metrics
from mockingbird.providers.wakeword.base import (
    MockWakeWord,
    OpenWakeWordProvider,
    SherpaOnnxWakeWord,
    build_wakeword,
    wakeword_enabled,
)
from mockingbird.providers.wakeword.sherpa import resolve_model_files
from mockingbird.runtime.appliance import Appliance
from mockingbird.wakeword.evaluate import append_trailing_silence, evaluate_wav, frames_from_buffer
from mockingbird.wakeword.harness import evaluate_manifest, select_threshold, threshold_sweep
from mockingbird.wakeword.manifest import assert_split_integrity, load_manifest, write_manifest


def test_ring_buffer_bounds_and_clear() -> None:
    ring = RingBuffer(0.1, sample_rate=16000)
    frame = tone(0.05).pcm
    for _ in range(8):
        ring.push(frame)
    assert ring.duration_seconds <= 0.1 + 1e-6
    tail = ring.tail(50)
    assert tail.duration_seconds <= 0.05 + 1e-3
    ring.clear()
    assert ring.size_bytes == 0
    with pytest.raises(ValueError):
        RingBuffer(6.0)
    with pytest.raises(ValueError):
        RingBuffer(0)


def test_frame_assembler() -> None:
    assembler = FrameAssembler(4)
    assert assembler.push(b"\x00\x01") == []
    frames = assembler.push(b"\x02\x03\x04\x05")
    assert frames == [b"\x00\x01\x02\x03"]
    assembler.clear()
    with pytest.raises(ValueError):
        FrameAssembler(1)


def test_wakeword_config_validation(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("[wakeword]\nthreshold = -1\n", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_settings(config_path=path, environ={})
    path.write_text("[wakeword]\npreroll_ms = 9000\n", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_settings(config_path=path, environ={})
    settings = load_settings(environ={})
    assert settings.wakeword.enabled is False
    assert settings.wakeword.provider == "disabled"
    assert wakeword_enabled(settings.wakeword) is False


def test_build_sherpa_and_aliases() -> None:
    built = build_wakeword(WakeWordConfig(provider="sherpa-onnx", enabled=True))
    assert built.name == "sherpa-onnx"
    assert built.health().available is False
    mock = build_wakeword(WakeWordConfig(provider="mock", enabled=True))
    mock.reset()
    mock.close()
    energy = build_wakeword(WakeWordConfig(provider="energy"))
    energy.reset()
    disabled = build_wakeword(WakeWordConfig(provider="disabled"))
    disabled.reset()
    disabled.close()


def test_sherpa_missing_and_invalid_model(tmp_path: Path) -> None:
    missing = SherpaOnnxWakeWord(
        WakeWordConfig(provider="sherpa-onnx", model_path=str(tmp_path / "nope"))
    )
    assert missing.health().available is False
    event = missing.process(tone(0.03))
    assert event.detected is False
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    invalid = SherpaOnnxWakeWord(
        WakeWordConfig(
            provider="sherpa-onnx",
            model_path=str(model_dir),
            keywords_file=str(tmp_path / "missing.txt"),
        )
    )
    assert "keywords file not found" in invalid.health().detail
    with pytest.raises(FileNotFoundError):
        resolve_model_files(model_dir, use_int8=True)


def test_sherpa_fake_module(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    for name in (
        "tokens.txt",
        "encoder-epoch-12-avg-2-chunk-16-left-64.onnx",
        "decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
        "joiner-epoch-12-avg-2-chunk-16-left-64.onnx",
    ):
        (model_dir / name).write_text("x", encoding="utf-8")
    keywords = tmp_path / "kw.txt"
    keywords.write_text("▁MO CK ING B IR D @MOCKINGBIRD\n", encoding="utf-8")

    class Stream:
        def accept_waveform(self, sample_rate: int, samples: object) -> None:
            return None

    class Spotter:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs

        def create_stream(self) -> Stream:
            return Stream()

        def is_ready(self, stream: Stream) -> bool:
            return True

        def decode_stream(self, stream: Stream) -> None:
            return None

        def get_result(self, stream: Stream) -> str:
            return "MOCKINGBIRD"

        def reset_stream(self, stream: Stream) -> None:
            return None

    module = types.SimpleNamespace(KeywordSpotter=Spotter)
    monkeypatch.setitem(sys.modules, "sherpa_onnx", module)
    provider = SherpaOnnxWakeWord(
        WakeWordConfig(
            provider="sherpa-onnx",
            enabled=True,
            phrase="mockingbird",
            model_path=str(model_dir),
            keywords_file=str(keywords),
            threshold=0.15,
            cooldown_seconds=10.0,
            use_int8=False,
        )
    )
    assert provider.health().available is True
    first = provider.process(tone(0.03))
    assert first.detected is True
    assert first.confidence is None
    second = provider.process(tone(0.03))
    assert second.detected is False
    assert second.metadata.get("suppressed") == "cooldown"
    bad = provider.process(AudioBuffer(pcm=b"\x00\x00", sample_rate=8000))
    assert bad.detected is False
    provider.reset()
    provider.close()
    assert provider.health().available is False


def test_sherpa_process_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    for name in (
        "tokens.txt",
        "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
        "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
        "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    ):
        (model_dir / name).write_text("x", encoding="utf-8")
    keywords = tmp_path / "kw.txt"
    keywords.write_text("x\n", encoding="utf-8")

    class Stream:
        def accept_waveform(self, sample_rate: int, samples: object) -> None:
            raise RuntimeError("decode failed")

    class Spotter:
        def __init__(self, **kwargs: object) -> None:
            return None

        def create_stream(self) -> Stream:
            return Stream()

    monkeypatch.setitem(sys.modules, "sherpa_onnx", types.SimpleNamespace(KeywordSpotter=Spotter))
    provider = SherpaOnnxWakeWord(
        WakeWordConfig(
            provider="sherpa-onnx",
            model_path=str(model_dir),
            keywords_file=str(keywords),
        )
    )
    event = provider.process(tone(0.03))
    assert event.detected is False
    assert "decode failed" in str(event.metadata.get("error"))


def test_openwakeword_from_builtin(monkeypatch: pytest.MonkeyPatch) -> None:
    class Model:
        HEY_JARVIS = "hey"
        ALEXA = "alexa"

    class Features:
        @classmethod
        def from_builtin(cls) -> Features:
            return cls()

        def process_streaming(self, audio: bytes) -> list[bytes]:
            return [audio]

        def reset(self) -> None:
            return None

        def close(self) -> None:
            return None

    class Engine:
        @classmethod
        def from_builtin(cls, model: object) -> Engine:
            return cls()

        def process_streaming(self, features: object) -> list[float]:
            return [0.9]

        def reset(self) -> None:
            return None

        def close(self) -> None:
            return None

    module = types.SimpleNamespace(Model=Model, OpenWakeWord=Engine, OpenWakeWordFeatures=Features)
    monkeypatch.setitem(sys.modules, "pyopen_wakeword", module)
    provider = OpenWakeWordProvider(
        WakeWordConfig(provider="openwakeword", phrase="alexa", threshold=0.5, cooldown_seconds=10)
    )
    event = provider.process(tone(0.05))
    assert event.detected is True
    suppressed = provider.process(tone(0.05))
    assert suppressed.detected is False
    provider.reset()
    provider.close()


def test_evaluate_mock_wav(tmp_path: Path) -> None:
    path = tmp_path / "clip.wav"
    write_wav(path, tone(0.2))
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(provider="mock", enabled=True)
    report = evaluate_wav(settings, path)
    assert report["detection_count"] >= 1
    assert report["frame_size_ms"] == 30
    assert "inference_latency_seconds" in report
    frames = frames_from_buffer(silence(0.06), 30)
    assert frames
    assert report["eval_trailing_silence_ms"] == 800
    assert report["audio_duration_seconds"] == pytest.approx(0.2)
    padded = append_trailing_silence(tone(0.1), 100)
    assert padded.duration_seconds == pytest.approx(0.2)
    assert append_trailing_silence(tone(0.1), 0).duration_seconds == pytest.approx(0.1)


def test_manifest_integrity_and_harness(tmp_path: Path) -> None:
    pos = tmp_path / "pos.wav"
    neg = tmp_path / "neg.wav"
    write_wav(pos, tone(0.2, amplitude=5000))
    write_wav(neg, silence(0.4))
    items = [
        {
            "source_id": "pos-a",
            "path": str(pos),
            "label": "positive",
            "split": "validation",
            "sha256": "aaa",
            "synthetic": True,
            "phrase_end_seconds": 0.2,
        },
        {
            "source_id": "neg-a",
            "path": str(neg),
            "label": "negative",
            "split": "validation",
            "sha256": "bbb",
            "synthetic": True,
        },
        {
            "source_id": "emb-a",
            "path": str(pos),
            "label": "embedded_positive",
            "split": "validation",
            "sha256": "eee",
            "synthetic": True,
            "phrase_end_seconds": 0.2,
        },
        {
            "source_id": "pos-b",
            "path": str(pos),
            "label": "positive",
            "split": "test",
            "sha256": "ccc",
            "synthetic": True,
            "phrase_end_seconds": 0.2,
        },
    ]
    manifest = tmp_path / "manifest.json"
    write_manifest(manifest, items, metadata={"synthetic": True})
    loaded = load_manifest(manifest)
    assert len(loaded) == 4
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(provider="mock", enabled=True, cooldown_seconds=0.0)
    report = evaluate_manifest(settings, manifest, split="validation")
    assert report["counts"]["true_positives"] == 1
    assert report["embedded_positive"]["total"] == 1
    assert report["negative_audio_seconds"] > 0
    sweep = threshold_sweep(settings, manifest, split="validation", thresholds=[0.5], scores=[1.5])
    assert sweep["selected"] is not None
    leaked = [
        *items,
        {
            "source_id": "pos-a",
            "path": str(pos),
            "label": "positive",
            "split": "test",
            "sha256": "aaa",
        },
    ]
    with pytest.raises(ValueError):
        assert_split_integrity(leaked)
    with pytest.raises(FileNotFoundError):
        load_manifest(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"items": "nope"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_manifest(bad)
    assert select_threshold([]) is None


@pytest.mark.asyncio
async def test_runtime_preroll_mute_and_playback_suppression() -> None:
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(
        provider="mock", enabled=True, preroll_ms=200, cooldown_seconds=0.0
    )
    appliance = Appliance(settings)
    await appliance.start()
    assert appliance.snapshot().wake_status in {"listening", "disabled", "error"}
    appliance.mute()
    assert appliance.wake_status == "muted"
    assert appliance._ring.size_bytes == 0
    appliance.unmute()
    await appliance.start_idle_loop()
    for _ in range(50):
        if appliance.transcript:
            break
        await __import__("asyncio").sleep(0.05)
    await appliance.stop()
    assert appliance.transcript
    metrics = appliance.metrics.render()
    assert b"mockingbird_wakeword_detections_total" in metrics
    assert b"mockingbird_audio_buffer_duration_seconds" in metrics


@pytest.mark.asyncio
async def test_preroll_preserved_on_wake_conversation() -> None:
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(provider="mock", enabled=True, preroll_ms=100)
    appliance = Appliance(settings)
    await appliance.start()
    preroll = tone(0.1, frequency=330.0)
    snap = await appliance.run_conversation(trigger="wakeword", preroll=preroll)
    await appliance.stop()
    assert snap.transcript


def test_cli_wakeword_offline(tmp_path: Path, sample_wav: Path) -> None:
    config = Path("config/mockingbird.mock.toml")
    assert main(["--config", str(config), "wakeword", "doctor"]) == 0
    assert main(["--config", str(config), "wakeword", "models"]) == 0
    settings_config = tmp_path / "eval.toml"
    settings_config.write_text(
        "\n".join(
            [
                "[wakeword]",
                'provider = "mock"',
                "enabled = true",
            ]
        ),
        encoding="utf-8",
    )
    assert (
        main(["--config", str(settings_config), "wakeword", "evaluate", "--file", str(sample_wav)])
        == 0
    )
    manifest = tmp_path / "manifest.json"
    write_wav(tmp_path / "n.wav", silence(0.2))
    write_manifest(
        manifest,
        [
            {
                "source_id": "n",
                "path": str(tmp_path / "n.wav"),
                "label": "negative",
                "split": "validation",
                "sha256": "n",
                "synthetic": True,
            }
        ],
        metadata={},
    )
    assert (
        main(
            [
                "--config",
                str(settings_config),
                "wakeword",
                "calibrate",
                "--manifest",
                str(manifest),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "--config",
                str(settings_config),
                "wakeword",
                "calibrate",
                "--manifest",
                str(manifest),
                "--split",
                "test",
            ]
        )
        == 2
    )
    assert (
        main(["--config", str(settings_config), "wakeword", "benchmark", "--seconds", "0.2"]) == 0
    )
    assert (
        main(
            [
                "--config",
                str(settings_config),
                "wakeword",
                "benchmark",
                "--file",
                str(sample_wav),
                "--realtime",
            ]
        )
        == 0
    )


def test_metric_cardinality() -> None:
    metrics = Metrics()
    metrics.wakeword_detections_total.labels(provider="sherpa-onnx").inc()
    metrics.wakeword_suppressed_total.labels(reason="playback").inc()
    payload = metrics.render().decode("utf-8")
    assert "pcm" not in payload
    assert 'reason="playback"' in payload


def test_mock_wakeword_reset() -> None:
    provider = MockWakeWord(trigger_after=2)
    assert provider.process(tone(0.03)).detected is False
    provider.reset()
    assert provider.process(tone(0.03)).detected is False


@pytest.mark.asyncio
async def test_mock_and_file_streams(tmp_path: Path) -> None:
    capture = __import__("mockingbird.audio.capture", fromlist=["MockCapture"]).MockCapture(
        tone(0.09)
    )
    await capture.start_stream(frame_ms=30)
    first = await capture.read_frame(frame_ms=30)
    assert first.pcm
    await capture.close()
    path = tmp_path / "clip.wav"
    write_wav(path, tone(0.09))
    files = __import__("mockingbird.audio.capture", fromlist=["FileCapture"]).FileCapture(
        path, max_bytes=100000
    )
    await files.start_stream()
    frame = await files.read_frame(frame_ms=30)
    assert frame.frame_count > 0
    preroll = tone(0.03)
    joined = await files.record_utterance(
        max_seconds=1,
        vad=__import__("mockingbird.providers.vad.energy", fromlist=["EnergyVad"]).EnergyVad(),
        capture_timeout_seconds=1,
        preroll=preroll,
    )
    assert joined.duration_seconds > preroll.duration_seconds
    await files.close()


def test_remaining_wakeword_validators(tmp_path: Path) -> None:
    path = tmp_path / "cfg.toml"
    for body in (
        "[wakeword]\nkeywords_score = -0.1\n",
        "[wakeword]\ncooldown_seconds = -1\n",
        "[wakeword]\npost_playback_cooldown_ms = 20000\n",
        "[wakeword]\ndetector_frame_ms = 5\n",
        "[wakeword]\nbuffer_seconds = 9\n",
        "[wakeword]\nnum_threads = 9\n",
        "[wakeword]\nnum_trailing_blanks = 99\n",
        "[wakeword]\neval_trailing_silence_ms = 9000\n",
    ):
        path.write_text(body, encoding="utf-8")
        with pytest.raises(ConfigurationError):
            load_settings(config_path=path, environ={})


def test_cli_wakeword_listen_mock() -> None:
    config = Path("config/mockingbird.wakeword-mock.toml")
    assert main(["--config", str(config), "wakeword", "listen", "--seconds", "0.2"]) == 0


def test_manifest_list_payload(tmp_path: Path) -> None:
    path = tmp_path / "list.json"
    path.write_text(
        json.dumps([{"source_id": "a", "split": "train", "sha256": "1"}]),
        encoding="utf-8",
    )
    assert load_manifest(path)[0]["source_id"] == "a"
    bad = tmp_path / "baditem.json"
    bad.write_text(json.dumps({"items": ["x"]}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_manifest(bad)
