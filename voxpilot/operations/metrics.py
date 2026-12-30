"""Zero-dependency Prometheus text exposition registry with bounded cardinality."""

from __future__ import annotations

import math
from collections import Counter
from threading import Lock

LATENCY_BUCKETS_MS = (10, 25, 50, 100, 250, 500, 1000, 2500, 5000)

_ALLOWED_OUTCOMES = frozenset(
    {"ok", "invalid", "conflict", "unavailable", "cancelled", "timeout", "error", "rejected"}
)
_ALLOWED_STAGES = frozenset(
    {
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
)
_ALLOWED_WARNINGS = frozenset({"too_quiet", "clipped", "high_noise", "very_short"})


def _esc(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "")


class MetricsRegistry:
    """Thread-safe metrics store exporting Prometheus 0.0.4 text format."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._http_requests: Counter[str] = Counter()
        self._stage_bucket_counts: dict[str, list[int]] = {}
        self._stage_counts: Counter[str] = Counter()
        self._stage_sums: dict[str, float] = {}
        self._asr_utterances: Counter[str] = Counter()
        self._audio_warnings: Counter[str] = Counter()
        self._barge_ins = 0
        self._rate_limited = 0
        self._active_streams = 0
        self._circuit_state = 0.0  # 0=closed, 0.5=half_open, 1=open

    def observe_stage(self, stage: str, outcome: str, elapsed_ms: float) -> None:
        if stage not in _ALLOWED_STAGES or outcome not in _ALLOWED_OUTCOMES:
            return
        if not isinstance(elapsed_ms, (int, float)) or not math.isfinite(elapsed_ms):
            return
        value = max(0.0, float(elapsed_ms))
        with self._lock:
            if stage == "http":
                self._http_requests[outcome] += 1
            elif stage == "asr_final":
                self._asr_utterances[outcome] += 1
            if outcome == "ok":
                buckets = self._stage_bucket_counts.setdefault(
                    stage, [0] * (len(LATENCY_BUCKETS_MS) + 1)
                )
                for idx, bound in enumerate(LATENCY_BUCKETS_MS):
                    if value <= bound:
                        buckets[idx] += 1
                buckets[-1] += 1  # +Inf
                self._stage_counts[stage] += 1
                self._stage_sums[stage] = self._stage_sums.get(stage, 0.0) + value

    def inc_barge_in(self) -> None:
        with self._lock:
            self._barge_ins += 1

    def inc_rate_limited(self) -> None:
        with self._lock:
            self._rate_limited += 1

    def inc_audio_warning(self, warning: str) -> None:
        if warning not in _ALLOWED_WARNINGS:
            return
        with self._lock:
            self._audio_warnings[warning] += 1

    def set_active_streams(self, count: int) -> None:
        with self._lock:
            self._active_streams = max(0, int(count))

    def set_circuit_state(self, state: str) -> None:
        mapping = {"closed": 0.0, "half_open": 0.5, "open": 1.0}
        with self._lock:
            self._circuit_state = mapping.get(state, 0.0)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "http_requests": dict(self._http_requests),
                "asr_utterances": dict(self._asr_utterances),
                "audio_warnings": dict(self._audio_warnings),
                "barge_in_cancels": self._barge_ins,
                "rate_limited": self._rate_limited,
                "active_audio_streams": self._active_streams,
                "circuit_state": self._circuit_state,
                "stages_recorded": dict(self._stage_counts),
            }

    def render_prometheus(self) -> str:
        """Render Prometheus exposition text format 0.0.4."""
        lines: list[str] = []
        with self._lock:
            lines.append("# HELP voxpilot_http_requests_total Total HTTP requests by outcome.")
            lines.append("# TYPE voxpilot_http_requests_total counter")
            for outcome, count in sorted(self._http_requests.items()):
                lines.append(f'voxpilot_http_requests_total{{outcome="{_esc(outcome)}"}} {count}')

            lines.append(
                "# HELP voxpilot_asr_utterances_total Completed ASR utterances by outcome."
            )
            lines.append("# TYPE voxpilot_asr_utterances_total counter")
            for outcome, count in sorted(self._asr_utterances.items()):
                lines.append(f'voxpilot_asr_utterances_total{{outcome="{_esc(outcome)}"}} {count}')

            lines.append(
                "# HELP voxpilot_audio_quality_warnings_total Audio DSP quality warnings by type."
            )
            lines.append("# TYPE voxpilot_audio_quality_warnings_total counter")
            for warning, count in sorted(self._audio_warnings.items()):
                lines.append(
                    f'voxpilot_audio_quality_warnings_total{{warning="{_esc(warning)}"}} {count}'
                )

            lines.append(
                "# HELP voxpilot_barge_in_cancels_total Playback interruption cancellations."
            )
            lines.append("# TYPE voxpilot_barge_in_cancels_total counter")
            lines.append(f"voxpilot_barge_in_cancels_total {self._barge_ins}")

            lines.append("# HELP voxpilot_rate_limited_total Requests rejected by token bucket.")
            lines.append("# TYPE voxpilot_rate_limited_total counter")
            lines.append(f"voxpilot_rate_limited_total {self._rate_limited}")

            lines.append(
                "# HELP voxpilot_active_audio_streams Currently open WebSocket audio calls."
            )
            lines.append("# TYPE voxpilot_active_audio_streams gauge")
            lines.append(f"voxpilot_active_audio_streams {self._active_streams}")

            lines.append(
                "# HELP voxpilot_provider_circuit_state LLM circuit breaker (0=closed, 0.5=half_open, 1=open)."
            )
            lines.append("# TYPE voxpilot_provider_circuit_state gauge")
            lines.append(f"voxpilot_provider_circuit_state {self._circuit_state}")

            lines.append(
                "# HELP voxpilot_stage_duration_ms Pipeline stage latency histogram in milliseconds."
            )
            lines.append("# TYPE voxpilot_stage_duration_ms histogram")
            for stage in sorted(self._stage_bucket_counts):
                buckets = self._stage_bucket_counts[stage]
                for idx, bound in enumerate(LATENCY_BUCKETS_MS):
                    lines.append(
                        f'voxpilot_stage_duration_ms_bucket{{stage="{_esc(stage)}",le="{bound}"}} {buckets[idx]}'
                    )
                lines.append(
                    f'voxpilot_stage_duration_ms_bucket{{stage="{_esc(stage)}",le="+Inf"}} {buckets[-1]}'
                )
                lines.append(
                    f'voxpilot_stage_duration_ms_sum{{stage="{_esc(stage)}"}} {self._stage_sums[stage]:.2f}'
                )
                lines.append(
                    f'voxpilot_stage_duration_ms_count{{stage="{_esc(stage)}"}} {self._stage_counts[stage]}'
                )
        return "\n".join(lines) + "\n"
