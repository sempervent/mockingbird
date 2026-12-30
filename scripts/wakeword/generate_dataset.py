#!/usr/bin/env python3
"""Generate a synthetic English wake-word dataset outside Git.

Uses eSpeak NG and, when available, Piper LJSpeech (public domain).
Does not record household audio.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

POSITIVE = ["mockingbird", "hey mockingbird"]
HARD_NEGATIVES = [
    "mocking",
    "mockingbirds",
    "mockingjay",
    "hummingbird",
    "blackbird",
    "mocking board",
    "mocking word",
    "morning bird",
    "hey",
    "hey there",
]
CONVERSATIONAL_POSITIVES = [
    "the mockingbird sings",
]
ORDINARY = [
    "how is gamehendge doing",
    "what time is it",
    "turn on the lights",
    "good morning",
    "please remind me later",
    "the weather is cold today",
]
ESPEAK_VOICES = [
    "en-us",
    "en-gb",
    "en-gb-x-rp",
    "en-gb-scotland",
    "en-gb+m3",
]
PIPER_VOICES = {
    "en_US-kristin-medium": "piper kristin; LibriVox public domain",
    "en_US-john-medium": "piper john; LibriVox public domain; fine-tuned from kristin",
    "en_US-norman-medium": "piper norman; LibriVox public domain",
    "en_US-ljspeech-medium": "LJ Speech public domain; Piper engine GPL-3.0",
    "en_GB-cori-high": "piper cori; LibriVox public domain",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def write_pcm(path: Path, samples: np.ndarray, sample_rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(clipped.tobytes())


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError(f"expected 16-bit WAV: {path}")
    data = np.frombuffer(frames, dtype="<i2").astype(np.float64)
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data, rate


def resample(samples: np.ndarray, source: int, target: int = 16000) -> np.ndarray:
    if source == target or samples.size == 0:
        return samples
    duration = samples.size / float(source)
    count = max(1, round(duration * target))
    x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=count, endpoint=False)
    return np.interp(x_new, x_old, samples)


def run(args: list[str]) -> None:
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def synth_espeak(text: str, voice: str, dest: Path, speed: int, pitch: int) -> None:
    binary = shutil.which("espeak-ng")
    if binary is None:
        raise RuntimeError("espeak-ng is not installed")
    raw = dest.with_suffix(".raw.wav")
    run([binary, "-v", voice, "-s", str(speed), "-p", str(pitch), "-w", str(raw), text])
    samples, rate = read_wav(raw)
    write_pcm(dest, resample(samples, rate))
    raw.unlink(missing_ok=True)


def synth_piper(text: str, model: Path, dest: Path, piper: str, length_scale: float) -> None:
    raw = dest.with_suffix(".piper.wav")
    subprocess.run(
        [piper, "-m", str(model), "-f", str(raw), "--length-scale", str(length_scale)],
        input=text.encode("utf-8"),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    samples, rate = read_wav(raw)
    write_pcm(dest, resample(samples, rate))
    raw.unlink(missing_ok=True)


def augment(
    samples: np.ndarray,
    rng: random.Random,
    *,
    noise: bool,
    gain: float,
) -> tuple[np.ndarray, dict[str, object]]:
    audio = samples * gain
    params: dict[str, object] = {"gain": gain, "noise": noise}
    if noise:
        sigma = rng.uniform(80.0, 600.0)
        audio = audio + np.random.default_rng(rng.randint(0, 10_000_000)).normal(
            0.0, sigma, size=audio.shape
        )
        params["noise_sigma"] = sigma
    lead = int(16000 * rng.uniform(0.15, 0.40))
    tail = int(16000 * rng.uniform(0.45, 0.80))
    audio = np.concatenate([np.zeros(lead), audio, np.zeros(tail)])
    params["lead_samples"] = float(lead)
    params["tail_samples"] = float(tail)
    params["speech_samples"] = float(samples.size)
    return audio, params


VOICE_SPLITS = {
    "espeak:en-us": "train",
    "espeak:en-gb": "train",
    "piper:en_US-kristin-medium": "train",
    "piper:en_US-john-medium": "train",
    "piper:en_US-norman-medium": "train",
    "espeak:en-gb-x-rp": "validation",
    "piper:en_US-ljspeech-medium": "validation",
    "espeak:en-gb-scotland": "test",
    "espeak:en-gb+m3": "test",
    "piper:en_GB-cori-high": "test",
    "synthetic:silence": "train",
    "synthetic:hum": "validation",
    "synthetic:keyboard": "test",
}


def split_for_voice(voice_id: str) -> str:
    if voice_id in VOICE_SPLITS:
        return VOICE_SPLITS[voice_id]
    digest = hashlib.sha256(voice_id.encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 10
    if bucket <= 5:
        return "train"
    if bucket <= 7:
        return "validation"
    return "test"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("var/wakeword/datasets/synthetic-v2"))
    parser.add_argument("--seed", type=int, default=20261229)
    parser.add_argument("--piper", default="")
    parser.add_argument("--piper-model", type=Path, action="append", default=[])
    parser.add_argument("--voices-dir", type=Path, default=Path("var/wakeword/voices"))
    args = parser.parse_args()
    rng = random.Random(args.seed)
    np.random.seed(args.seed)
    out: Path = args.out
    wav_dir = out / "wav"
    wav_dir.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, object]] = []

    def add_item(
        *,
        source_id: str,
        phrase: str,
        voice: str,
        label: str,
        samples: np.ndarray,
        engine: str,
        license_terms: str,
        augmentation: dict[str, object],
    ) -> None:
        split = split_for_voice(voice)
        path = wav_dir / f"{source_id}.wav"
        write_pcm(path, samples)
        lead_raw = augmentation.get("lead_samples", 0.0)
        speech_raw = augmentation.get("speech_samples", float(len(samples)))
        lead = float(lead_raw) if isinstance(lead_raw, int | float) else 0.0
        speech = float(speech_raw) if isinstance(speech_raw, int | float) else float(len(samples))
        phrase_end = (lead + speech) / 16000.0
        items.append(
            {
                "source_id": source_id,
                "phrase": phrase,
                "speaker": voice,
                "engine": engine,
                "label": label,
                "split": split,
                "synthetic": True,
                "license": license_terms,
                "augmentation": augmentation,
                "path": str(path),
                "sha256": sha256_file(path),
                "phrase_end_seconds": phrase_end,
            }
        )

    index = 0
    phrases = (
        [(text, "positive") for text in POSITIVE]
        + [(text, "embedded_positive") for text in CONVERSATIONAL_POSITIVES]
        + [(text, "negative") for text in HARD_NEGATIVES + ORDINARY]
    )
    for voice in ESPEAK_VOICES:
        for phrase, label in phrases:
            for speed, pitch, gain, noise in (
                (130, 40, 0.7, False),
                (160, 50, 1.0, True),
            ):
                source_id = f"espeak-{index:04d}"
                tmp = wav_dir / f"{source_id}.src.wav"
                synth_espeak(phrase, voice, tmp, speed=speed, pitch=pitch)
                samples, _rate = read_wav(tmp)
                tmp.unlink(missing_ok=True)
                audio, aug = augment(samples, rng, noise=noise, gain=gain)
                aug.update({"speed": speed, "pitch": pitch, "voice": voice})
                add_item(
                    source_id=source_id,
                    phrase=phrase,
                    voice=f"espeak:{voice}",
                    label=label,
                    samples=audio,
                    engine="espeak-ng",
                    license_terms="eSpeak NG GPL-3.0; generated audio used locally for evaluation",
                    augmentation=aug,
                )
                index += 1

    piper_bin = args.piper or shutil.which("piper")
    piper_models = list(args.piper_model)
    if not piper_models:
        piper_models = [
            args.voices_dir / f"{name}.onnx"
            for name in PIPER_VOICES
            if (args.voices_dir / f"{name}.onnx").is_file()
        ]
    if piper_bin:
        for piper_model in piper_models:
            if not piper_model.is_file():
                continue
            voice_name = piper_model.name.removesuffix(".onnx")
            license_terms = PIPER_VOICES.get(voice_name, "see voice model card; generated locally")
            for phrase, label in phrases:
                for length_scale, gain, noise in (
                    (0.9, 0.8, False),
                    (1.0, 0.9, False),
                    (1.15, 1.0, True),
                ):
                    source_id = f"piper-{index:04d}"
                    tmp = wav_dir / f"{source_id}.src.wav"
                    synth_piper(phrase, piper_model, tmp, piper_bin, length_scale)
                    samples, _rate = read_wav(tmp)
                    tmp.unlink(missing_ok=True)
                    audio, aug = augment(samples, rng, noise=noise, gain=gain)
                    aug.update({"length_scale": length_scale, "voice": voice_name})
                    add_item(
                        source_id=source_id,
                        phrase=phrase,
                        voice=f"piper:{voice_name}",
                        label=label,
                        samples=audio,
                        engine="piper",
                        license_terms=license_terms,
                        augmentation=aug,
                    )
                    index += 1

    # Non-speech negatives: silence, tone-like appliance hum, keyboard-like clicks.
    for kind, maker in (
        ("silence", lambda n: np.zeros(n)),
        ("hum", lambda n: 800 * np.sin(2 * np.pi * 120 * np.arange(n) / 16000.0)),
        (
            "keyboard",
            lambda n: np.where(
                (np.arange(n) % 1600) < 40,
                4000 * np.random.default_rng(1).normal(0, 1, size=n),
                0,
            ),
        ),
    ):
        for seconds in (2.0, 8.0):
            source_id = f"noise-{kind}-{int(seconds)}"
            samples = maker(int(seconds * 16000))
            add_item(
                source_id=source_id,
                phrase="",
                voice=f"synthetic:{kind}",
                label="negative",
                samples=np.asarray(samples, dtype=np.float64),
                engine="numpy",
                license_terms="generated locally; no third-party recording",
                augmentation={"seconds": seconds, "kind": kind},
            )

    metadata = {
        "seed": args.seed,
        "sample_rate": 16000,
        "synthetic": True,
        "note": "Synthetic evaluation only. Not household acoustic acceptance.",
    }
    (out / "manifest.json").write_text(
        json.dumps({"metadata": metadata, "items": items}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(items)} items to {out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
