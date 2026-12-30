from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import pytest

from mockingbird.audio.buffer import AudioBuffer
from mockingbird.audio.capture import AlsaCapture, CaptureAdapter, FileCapture, MockCapture
from mockingbird.audio.ring import FrameAssembler, RingBuffer
from mockingbird.audio.wav import silence, tone, write_wav
from mockingbird.cancel import CancelToken
from mockingbird.cli import main
from mockingbird.config import AudioConfig, WakeWordConfig, mock_settings
from mockingbird.errors import AudioError, CancellationError
from mockingbird.providers.vad.energy import EnergyVad
from mockingbird.providers.wakeword.base import EnergyWakeWord, OpenWakeWordProvider
from mockingbird.providers.wakeword.sherpa import SherpaOnnxWakeWord, resolve_model_files
from mockingbird.runtime.appliance import Appliance
from mockingbird.runtime.state import ApplianceState
from mockingbird.wakeword.harness import _percentile, evaluate_manifest, select_threshold
from mockingbird.wakeword.manifest import sha256_file, write_manifest


class FakeStderr:
    def __init__(self, payload: bytes = b"") -> None:
        self.payload = payload

    async def read(self) -> bytes:
        return self.payload


class FakeStdout:
    def __init__(self, pcm: bytes, *, hang: bool = False) -> None:
        self.pcm = pcm
        self.offset = 0
        self.hang = hang

    async def readexactly(self, size: int) -> bytes:
        if self.hang:
            await asyncio.sleep(3)
        if self.offset >= len(self.pcm):
            raise asyncio.IncompleteReadError(b"", size)
        chunk = self.pcm[self.offset : self.offset + size]
        self.offset += size
        if len(chunk) < size:
            raise asyncio.IncompleteReadError(chunk, size)
        return chunk


class StreamProcess:
    def __init__(self, pcm: bytes, stderr: bytes = b"ended", stdout: object | None = None) -> None:
        self.stdout = stdout if stdout is not None else FakeStdout(pcm)
        self.stderr = FakeStderr(stderr)
        self.returncode = None

    def kill(self) -> None:
        self.returncode = -9

    async def wait(self) -> int:
        return self.returncode or 0


def test_ring_partial_trim_and_helpers() -> None:
    ring = RingBuffer(0.05, sample_rate=16000)
    ring.push(b"")
    ring.push(b"\x01\x00" * 900)
    assert ring.duration_seconds <= 0.05 + 1e-6
    assert ring.tail(0).pcm == b""
    assert ring.as_buffer().pcm
    ring.sample_rate = 0
    assert ring.duration_seconds == 0.0
    assembler = FrameAssembler(4)
    assert assembler.push(b"") == []


@pytest.mark.asyncio
async def test_default_adapter_and_file_edges(tmp_path: Path) -> None:
    class Tiny(CaptureAdapter):
        async def record(self, *, max_seconds: float, cancel: CancelToken | None = None):
            return tone(0.03)

    adapter = Tiny()
    await adapter.start_stream()
    frame = await adapter.read_frame()
    assert frame.pcm
    await adapter.close()

    class Empty(CaptureAdapter):
        async def frames(self, *, frame_ms: int = 30, cancel: CancelToken | None = None):
            if False:
                yield tone(0.03)

    empty = Empty()
    padded = await empty.read_frame()
    assert padded.pcm

    path = tmp_path / "short.wav"
    write_wav(path, tone(0.04))
    capture = FileCapture(path, max_bytes=100000)
    token = CancelToken()
    first = await capture.read_frame(frame_ms=30, cancel=token)
    assert first.pcm
    # Exhaust and pad.
    for _ in range(8):
        await capture.read_frame(frame_ms=30)
    await capture.close()

    mock = MockCapture(tone(0.02))
    await mock.read_frame(frame_ms=30)
    silent = await mock.read_frame(frame_ms=30)
    assert silent.pcm
    cancelled = CancelToken()
    cancelled.cancel()
    with pytest.raises(CancellationError):
        await mock.read_frame(cancel=cancelled)


@pytest.mark.asyncio
async def test_alsa_persistent_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    pcm = tone(0.5, amplitude=4000).pcm + silence(0.8).pcm

    async def fake_exec(*args: object, **kwargs: object) -> StreamProcess:
        return StreamProcess(pcm)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")
    capture = AlsaCapture(AudioConfig(backend="alsa", max_utterance_seconds=2))
    await capture.start_stream(frame_ms=30)
    await capture.start_stream(frame_ms=30)
    frame = await capture.read_frame(frame_ms=30)
    assert frame.pcm
    buffer = await capture.record_utterance(
        max_seconds=2,
        vad=EnergyVad(threshold=100, silence_seconds=0.05, min_speech_seconds=0.01),
        capture_timeout_seconds=1,
        preroll=tone(0.03, amplitude=4000),
        keep_stream=True,
    )
    assert buffer.frame_count > 0
    await capture.close()

    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: None)
    missing = AlsaCapture(AudioConfig(backend="alsa"))
    with pytest.raises(AudioError):
        await missing.start_stream()

    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")

    async def boom(*args: object, **kwargs: object) -> StreamProcess:
        raise OSError("no device")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", boom)
    with pytest.raises(AudioError):
        await capture.start_stream()


@pytest.mark.asyncio
async def test_alsa_read_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mockingbird.audio.capture.shutil.which", lambda name: "/usr/bin/arecord")

    async def no_stdout(*args: object, **kwargs: object) -> StreamProcess:
        return StreamProcess(b"", stdout=None)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", no_stdout)
    capture = AlsaCapture(AudioConfig(backend="alsa"))
    await capture.start_stream()
    with pytest.raises(AudioError):
        await capture.read_frame()
    await capture.close()

    async def hanging(*args: object, **kwargs: object) -> StreamProcess:
        process = StreamProcess(b"")
        process.stdout = FakeStdout(b"", hang=True)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", hanging)
    capture = AlsaCapture(AudioConfig(backend="alsa"))
    await capture.start_stream()
    with pytest.raises(AudioError):
        await capture.read_frame()
    await capture.close()

    async def ended(*args: object, **kwargs: object) -> StreamProcess:
        return StreamProcess(b"", stderr=b"device lost")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", ended)
    capture = AlsaCapture(AudioConfig(backend="alsa"))
    token = CancelToken()
    token.cancel()
    with pytest.raises(CancellationError):
        await capture.read_frame(cancel=token)
    await capture.start_stream()
    with pytest.raises(AudioError):
        await capture.read_frame()
    await capture.close()


def test_energy_empty_and_openwakeword_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    energy = EnergyWakeWord()
    assert energy.process(AudioBuffer(pcm=b"")).detected is False

    class Model:
        pass

    class Features:
        def process_streaming(self, audio: bytes) -> list[bytes]:
            raise RuntimeError("features failed")

    class Engine:
        @classmethod
        def from_builtin(cls, model: object) -> Engine:
            return cls()

    monkeypatch.setitem(
        sys.modules,
        "pyopen_wakeword",
        types.SimpleNamespace(Model=Model, OpenWakeWord=Engine, OpenWakeWordFeatures=Features),
    )
    missing = OpenWakeWordProvider(WakeWordConfig(provider="openwakeword"))
    assert missing.health().available is False

    class Model2:
        HEY_JARVIS = "hey"

    monkeypatch.setitem(
        sys.modules,
        "pyopen_wakeword",
        types.SimpleNamespace(Model=Model2, OpenWakeWord=Engine, OpenWakeWordFeatures=Features),
    )
    provider = OpenWakeWordProvider(WakeWordConfig(provider="openwakeword"))
    event = provider.process(tone(0.03))
    assert event.detected is False
    assert "features failed" in str(event.metadata.get("error"))
    bare = OpenWakeWordProvider(WakeWordConfig(provider="openwakeword"))
    bare._engine = None
    assert bare.process(tone(0.03)).detected is False


def test_sherpa_load_failures(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    no_keywords = SherpaOnnxWakeWord(
        WakeWordConfig(provider="sherpa-onnx", model_path=str(tmp_path))
    )
    assert "keywords_file is required" in no_keywords.health().detail

    model_dir = tmp_path / "model"
    model_dir.mkdir()
    keywords = tmp_path / "kw.txt"
    keywords.write_text("x\n", encoding="utf-8")
    monkeypatch.delitem(sys.modules, "sherpa_onnx", raising=False)
    import importlib

    original = importlib.import_module

    def fake_import(name: str, package: str | None = None) -> object:
        if name == "sherpa_onnx":
            raise ImportError("missing")
        return original(name, package)

    monkeypatch.setattr(importlib, "import_module", fake_import)
    missing = SherpaOnnxWakeWord(
        WakeWordConfig(
            provider="sherpa-onnx",
            model_path=str(model_dir),
            keywords_file=str(keywords),
        )
    )
    assert "not installed" in missing.health().detail

    for name in (
        "tokens.txt",
        "encoder-epoch-12-avg-2-chunk-16-left-64.onnx",
        "decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
        "joiner-epoch-12-avg-2-chunk-16-left-64.onnx",
    ):
        (model_dir / name).write_text("x", encoding="utf-8")
    files = resolve_model_files(model_dir, use_int8=True)
    assert files["encoder"].name.endswith(".onnx")

    class Boom:
        def __init__(self, **kwargs: object) -> None:
            raise RuntimeError("bad model")

    monkeypatch.setattr(importlib, "import_module", original)
    monkeypatch.setitem(sys.modules, "sherpa_onnx", types.SimpleNamespace(KeywordSpotter=Boom))
    broken = SherpaOnnxWakeWord(
        WakeWordConfig(
            provider="sherpa-onnx",
            model_path=str(model_dir),
            keywords_file=str(keywords),
            use_int8=False,
        )
    )
    assert "bad model" in broken.health().detail
    broken.reset()
    broken.close()


def test_cli_overrides_and_unavailable(tmp_path: Path, sample_wav: Path) -> None:
    config = tmp_path / "eval.toml"
    config.write_text('[wakeword]\nprovider = "mock"\nenabled = true\n', encoding="utf-8")
    assert (
        main(
            [
                "--config",
                str(config),
                "wakeword",
                "evaluate",
                "--file",
                str(sample_wav),
                "--model",
                "unused",
                "--keywords",
                "unused.txt",
                "--threshold",
                "0.2",
                "--provider",
                "mock",
            ]
        )
        == 0
    )
    manifest = tmp_path / "manifest.json"
    write_wav(tmp_path / "n.wav", silence(0.2))
    write_manifest(
        manifest,
        [
            {
                "source_id": "n",
                "path": "n.wav",
                "label": "negative",
                "split": "validation",
                "sha256": sha256_file(tmp_path / "n.wav"),
                "synthetic": True,
            }
        ],
        metadata={},
    )
    assert (
        main(
            [
                "--config",
                str(config),
                "wakeword",
                "benchmark",
                "--manifest",
                str(manifest),
            ]
        )
        == 0
    )
    bad = tmp_path / "sherpa.toml"
    bad.write_text('[wakeword]\nprovider = "sherpa-onnx"\n', encoding="utf-8")
    assert main(["--config", str(bad), "wakeword", "doctor"]) == 1
    assert main(["--config", str(bad), "wakeword", "listen", "--seconds", "0.1"]) == 1
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(provider="mock", enabled=True)
    report = evaluate_manifest(settings, manifest, split="validation")
    assert report["counts"]["false_positives"] == 1
    assert _percentile([], 0.5) is None
    assert _percentile([1.0], 0.9) == 1.0
    assert _percentile([1.0, 2.0, 3.0], 0.5) == 2.0
    assert select_threshold(
        [
            {
                "threshold": 0.2,
                "recall": 0.5,
                "precision": 0.5,
                "false_activations_per_hour": 1.0,
            }
        ]
    )


@pytest.mark.asyncio
async def test_suppression_and_degraded_wake() -> None:
    settings = mock_settings()
    settings.wakeword = WakeWordConfig(provider="mock", enabled=True)
    appliance = Appliance(settings)
    await appliance.start()
    appliance.playback.playing = True
    assert appliance._suppression_reason() == "playback"
    appliance.playback.playing = False
    appliance._suppress_until = 10**12
    assert appliance._suppression_reason() == "cooldown"
    appliance._suppress_until = 0
    appliance.machine.state = ApplianceState.SPEAKING
    assert appliance._suppression_reason() == "state"
    appliance.machine.state = ApplianceState.IDLE
    appliance.mute()
    assert appliance._suppression_reason() == "mute"
    await appliance.stop()


def test_listen_converse_mock() -> None:
    config = Path("config/mockingbird.wakeword-mock.toml")
    assert main(["--config", str(config), "wakeword", "listen", "--seconds", "0.2"]) == 0
    assert (
        main(["--config", str(config), "wakeword", "listen", "--seconds", "0.2", "--converse"]) == 0
    )
