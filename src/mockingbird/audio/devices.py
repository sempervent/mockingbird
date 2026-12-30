"""Audio device enumeration."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from mockingbird.errors import AudioError


@dataclass(frozen=True, slots=True)
class AudioDevice:
    identifier: str
    name: str
    kind: str
    backend: str


def list_devices(kind: str) -> list[AudioDevice]:
    if kind not in {"capture", "playback"}:
        raise AudioError(f"unknown device kind: {kind}")
    devices = [AudioDevice("mock", "Mock audio device", kind, "mock")]
    devices.extend(_alsa_devices(kind))
    devices.extend(_sounddevice_devices(kind))
    return devices


def _alsa_devices(kind: str) -> list[AudioDevice]:
    name = "arecord" if kind == "capture" else "aplay"
    binary = shutil.which(name)
    if binary is None:
        return []
    flag = "-l"
    try:
        completed = subprocess.run(  # noqa: S603
            [binary, flag],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    devices: list[AudioDevice] = []
    card_name = ""
    card_id = ""
    for line in completed.stdout.splitlines():
        if line.startswith("card "):
            # card 3: A21 [AIRHUG 21], device 0: USB Audio [USB Audio]
            try:
                prefix, rest = line.split(":", 1)
                card_id = prefix.split()[1]
                card_name = rest.split("[", 1)[1].split("]", 1)[0]
                device_part = rest.split("device ", 1)[1]
                device_index = device_part.split(":", 1)[0].strip()
            except (IndexError, ValueError):
                continue
            identifier = f"plughw:CARD={_card_token(line, card_id)},DEV={device_index}"
            devices.append(AudioDevice(identifier, card_name, kind, "alsa"))
    return devices


def _card_token(line: str, fallback: str) -> str:
    # Prefer the short ALSA card id between "card N:" and "[".
    try:
        after = line.split(":", 1)[1].strip()
        token = after.split("[", 1)[0].strip()
        return token or fallback
    except IndexError:
        return fallback


def _sounddevice_devices(kind: str) -> list[AudioDevice]:
    try:
        import importlib

        sd = importlib.import_module("sounddevice")
    except Exception:
        return []
    devices: list[AudioDevice] = []
    try:
        queried = sd.query_devices()
    except Exception:
        return []
    for index, info in enumerate(queried):
        channels = info["max_input_channels"] if kind == "capture" else info["max_output_channels"]
        if channels:
            devices.append(AudioDevice(str(index), str(info["name"]), kind, "sounddevice"))
    return devices


def microphone_accessible(device: str) -> tuple[bool, str]:
    snd = Path("/dev/snd")
    if not snd.exists():
        return False, "/dev/snd is not present"
    binary = shutil.which("arecord")
    if binary is None:
        return False, "arecord is not installed"
    try:
        completed = subprocess.run(  # noqa: S603
            [
                binary,
                "-D",
                device,
                "-f",
                "S16_LE",
                "-r",
                "16000",
                "-c",
                "1",
                "-d",
                "1",
                "/dev/null",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=4,
        )
    except subprocess.TimeoutExpired:
        return False, "microphone probe timed out"
    except OSError as exc:
        return False, str(exc)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "arecord failed").strip()
        return False, detail
    return True, "capture device opened"
