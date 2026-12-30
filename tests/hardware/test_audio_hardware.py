from __future__ import annotations

import pytest

from mockingbird.audio.devices import list_devices, microphone_accessible


@pytest.mark.hardware
def test_physical_devices_present() -> None:
    capture = [device for device in list_devices("capture") if device.backend == "alsa"]
    playback = [device for device in list_devices("playback") if device.backend == "alsa"]
    if not capture or not playback:
        pytest.skip("no ALSA devices available")
    assert capture
    assert playback


@pytest.mark.hardware
def test_microphone_probe() -> None:
    ok, detail = microphone_accessible("plughw:CARD=A21,DEV=0")
    if not ok:
        pytest.skip(detail)
    assert ok
