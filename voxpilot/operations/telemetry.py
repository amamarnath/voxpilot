from collections import deque
from threading import Lock

from .redact import redact


class Telemetry:
    def __init__(self, limit=256):
        self.events = deque(maxlen=limit)
        self.lock = Lock()

    def record(self, **event):
        safe = redact(**event)
        with self.lock:
            self.events.append(safe)
        return safe

    def snapshot(self):
        with self.lock:
            return list(self.events)

    def outcome_counts(self):
        from collections import Counter

        return dict(Counter(f"{row['stage']}:{row['outcome']}" for row in self.snapshot()))

    def latency_summary(self):
        import math

        stages = ("asr_final", "turn_playback", "reply_playback", "cancel_flush")
        rows = self.snapshot()
        out = {}
        for stage in stages:
            values = sorted(
                r["elapsed_ms"] for r in rows if r["stage"] == stage and r["outcome"] == "ok"
            )
            if values:
                out[stage] = {
                    "samples": len(values),
                    "p50_ms": values[math.ceil(len(values) * 0.5) - 1],
                    "p95_ms": values[math.ceil(len(values) * 0.95) - 1],
                }
        return out
