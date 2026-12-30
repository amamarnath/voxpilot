"""Unit tests for pure-Python PCM audio quality diagnostics and adaptive VAD floor."""

import math
import struct

import pytest

from voxpilot.audio.quality import analyze_utterance
from voxpilot.audio.segmenter import Utterances


def _tone(amplitude: int, frames: int = 25, freq: float = 440.0) -> bytes:
    total = frames * 320
    samples = [
        max(-32768, min(32767, round(amplitude * math.sin(2 * math.pi * freq * i / 16000))))
        for i in range(total)
    ]
    return struct.pack(f"<{total}h", *samples)


def test_healthy_speech_has_no_warnings():
    pcm = _tone(9000, frames=30)
    q = analyze_utterance(pcm, noise_floor_rms=120.0)
    assert q.duration_ms == 600
    assert q.warnings == []
    assert q.snr_db > 20.0
    assert q.speech_ratio == 1.0
    assert q.clipping_ratio == 0.0


def test_silence_and_short_clip_emit_warnings():
    pcm = _tone(0, frames=5)
    q = analyze_utterance(pcm)
    assert "very_short" in q.warnings
    assert "too_quiet" in q.warnings


def test_clipped_audio_detected():
    pcm = _tone(36000, frames=25)
    q = analyze_utterance(pcm)
    assert "clipped" in q.warnings
    assert q.clipping_ratio > 0.01


def test_high_noise_floor_triggers_low_snr_warning():
    pcm = _tone(220, frames=25)
    q = analyze_utterance(pcm, noise_floor_rms=200.0)
    assert "high_noise" in q.warnings
    assert q.snr_db < 6.0


def test_invalid_pcm_rejected():
    with pytest.raises(ValueError):
        analyze_utterance(b"x")


def test_adaptive_segmenter_raises_floor_smoothly_and_bounds_it():
    seg = Utterances(threshold=180, adaptive=True)
    initial = seg.effective_threshold
    steady_noise = _tone(160, frames=1)  # rms ~113
    for _ in range(25):
        kind, data = seg.feed(steady_noise)
        assert kind is None and data is None
    assert seg.noise_floor >= 100.0
    assert initial <= seg.effective_threshold <= 420.0
