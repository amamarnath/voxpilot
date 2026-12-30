"""Pure-Python audio signal quality diagnostics for 16 kHz mono PCM16 utterances.

Computes loudness, peak headroom, clipping ratio, estimated SNR, and actionable
warnings without persisting audio bytes or adding heavy native dependencies.
"""

from __future__ import annotations

import math
import struct
from dataclasses import asdict, dataclass

SAMPLE_RATE = 16000
FRAME_SAMPLES = 320  # 20 ms
FRAME_BYTES = FRAME_SAMPLES * 2
FULL_SCALE = 32768.0
MIN_DBFS = -96.0


def _to_dbfs(amplitude: float) -> float:
    if amplitude <= 0.0:
        return MIN_DBFS
    return round(max(MIN_DBFS, 20.0 * math.log10(amplitude / FULL_SCALE)), 1)


@dataclass(frozen=True)
class AudioQuality:
    duration_ms: int
    rms_dbfs: float
    peak_dbfs: float
    clipping_ratio: float
    snr_db: float
    speech_ratio: float
    warnings: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def analyze_utterance(
    pcm: bytes,
    *,
    noise_floor_rms: float = 120.0,
    speech_threshold: float = 180.0,
) -> AudioQuality:
    """Measure signal quality of a 16 kHz signed 16-bit little-endian mono clip."""
    if not isinstance(pcm, (bytes, bytearray)) or len(pcm) < 2 or len(pcm) % 2:
        raise ValueError("Expected non-empty 16-bit PCM bytes.")

    total_samples = len(pcm) // 2
    samples = struct.unpack(f"<{total_samples}h", pcm)
    duration_ms = round((total_samples / SAMPLE_RATE) * 1000)

    sum_sq = 0.0
    peak = 0
    clipped = 0
    for s in samples:
        a = abs(s)
        sum_sq += s * s
        peak = max(peak, a)
        if a >= 32760:
            clipped += 1

    rms = math.sqrt(sum_sq / total_samples)
    clipping_ratio = round(clipped / total_samples, 4)

    # Frame-level energy distribution to separate active speech from pauses.
    active_frames = 0
    frame_count = 0
    active_sq = []
    for offset in range(0, total_samples - FRAME_SAMPLES + 1, FRAME_SAMPLES):
        window = samples[offset : offset + FRAME_SAMPLES]
        f_rms = math.sqrt(sum(v * v for v in window) / FRAME_SAMPLES)
        frame_count += 1
        if f_rms >= speech_threshold:
            active_frames += 1
            active_sq.append(f_rms * f_rms)

    speech_ratio = round(active_frames / frame_count, 3) if frame_count else 0.0
    speech_rms = math.sqrt(sum(active_sq) / len(active_sq)) if active_sq else rms
    floor = max(1.0, float(noise_floor_rms))
    snr_db = round(max(-20.0, min(60.0, 20.0 * math.log10(max(1.0, speech_rms) / floor))), 1)

    warnings: list[str] = []
    if duration_ms < 320:
        warnings.append("very_short")
    if rms < 140.0 or _to_dbfs(rms) < -47.0:
        warnings.append("too_quiet")
    if clipping_ratio >= 0.005:
        warnings.append("clipped")
    if snr_db < 6.0 and rms >= 140.0:
        warnings.append("high_noise")

    return AudioQuality(
        duration_ms=duration_ms,
        rms_dbfs=_to_dbfs(rms),
        peak_dbfs=_to_dbfs(float(peak)),
        clipping_ratio=clipping_ratio,
        snr_db=snr_db,
        speech_ratio=speech_ratio,
        warnings=warnings,
    )
