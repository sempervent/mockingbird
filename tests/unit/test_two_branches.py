from __future__ import annotations

from mockingbird.api.auth import extract_bearer


def test_extract_bearer_variants() -> None:
    assert extract_bearer(None) is None
    assert extract_bearer("Basic abc") is None
    assert extract_bearer("Bearer ") is None
    assert extract_bearer("Bearer token") == "token"
    assert extract_bearer("bearer another") == "another"


def test_empty_audio_branches() -> None:
    from mockingbird.audio.analysis import analyze
    from mockingbird.audio.buffer import AudioBuffer

    stats = analyze(
        AudioBuffer(pcm=b""),
        silence_rms_threshold=1,
        clipping_peak_threshold=1,
    )
    assert stats.silent
    assert AudioBuffer(pcm=b"abc", sample_width=0).frame_count == 0
