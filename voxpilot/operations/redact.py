"""Fail closed: allow measured, enumerated fields only."""

import hashlib
import math

STAGES = {
    "http",
    "audio",
    "agent",
    "database",
    "recovery",
    "asr_final",
    "turn_playback",
    "reply_playback",
    "cancel_flush",
}
OUTCOMES = {"ok", "invalid", "conflict", "unavailable", "cancelled", "timeout", "error", "rejected"}


def redact(*, trace_id, stage, outcome, elapsed_ms, **_untrusted):
    if stage not in STAGES or outcome not in OUTCOMES:
        raise ValueError("Invalid telemetry enum.")
    if type(elapsed_ms) not in (int, float) or not math.isfinite(elapsed_ms) or elapsed_ms < 0:
        raise ValueError("Invalid telemetry timing.")
    return {
        "trace": hashlib.sha256(str(trace_id).encode()).hexdigest()[:16],
        "stage": stage,
        "outcome": outcome,
        "elapsed_ms": round(elapsed_ms, 2),
    }
