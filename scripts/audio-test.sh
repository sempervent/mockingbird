#!/usr/bin/env bash
set -euo pipefail

capture_device="${CAPTURE_DEVICE:-plughw:CARD=A21,DEV=0}"
playback_device="${PLAYBACK_DEVICE:-plughw:CARD=vc4hdmi0,DEV=0}"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

echo "Capture devices:"
arecord -l || true
echo
echo "Playback devices:"
aplay -l || true
echo

echo "Recording 1 second from ${capture_device}"
arecord -D "$capture_device" -f S16_LE -r 16000 -c 1 -d 1 "$tmpdir/capture.wav"
python3 - "$tmpdir/capture.wav" <<'PY'
import array
import math
import sys
import wave

path = sys.argv[1]
with wave.open(path, "rb") as handle:
    frames = handle.readframes(handle.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
rms = math.sqrt(sum(sample * sample for sample in samples) / max(1, len(samples)))
peak = max((abs(sample) for sample in samples), default=0)
print(f"capture rms={rms:.1f} peak={peak}")
if rms < 20:
    print("warning: capture looks silent", file=sys.stderr)
PY

echo "Playing a short tone on ${playback_device}"
python3 - "$tmpdir/tone.wav" <<'PY'
import math
import struct
import sys
import wave

path = sys.argv[1]
rate = 16000
duration = 0.4
freq = 440.0
with wave.open(path, "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(rate)
    frames = bytearray()
    for index in range(int(rate * duration)):
        sample = int(8000 * math.sin(2 * math.pi * freq * index / rate))
        frames.extend(struct.pack("<h", sample))
    handle.writeframes(frames)
PY
aplay -D "$playback_device" -q "$tmpdir/tone.wav"
echo "Audio test complete. Temporary files were removed."
