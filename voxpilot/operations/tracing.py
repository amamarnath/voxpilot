"""W3C Trace Context propagation and bounded redacted span recorder."""

from __future__ import annotations

import re
import secrets
import time
from collections import deque
from contextlib import contextmanager
from threading import Lock
from typing import Any

_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")
_SAFE_ATTR_KEYS = frozenset(
    {
        "stage",
        "outcome",
        "status_code",
        "method",
        "language",
        "provider",
        "warnings",
        "duration_ms",
        "epoch",
        "uncertain",
        "requires_review",
    }
)


def parse_traceparent(header: str | None) -> tuple[str, str | None]:
    """Extract (trace_id, parent_span_id) from a W3C traceparent header, or mint a new trace."""
    if header:
        match = _TRACEPARENT_RE.fullmatch(header.strip().lower())
        if match:
            trace_id, parent_id = match.group(1), match.group(2)
            if trace_id != "0" * 32 and parent_id != "0" * 16:
                return trace_id, parent_id
    return secrets.token_hex(16), None


def format_traceparent(trace_id: str, span_id: str) -> str:
    return f"00-{trace_id}-{span_id}-01"


def _sanitize_attrs(attrs: dict[str, Any] | None) -> dict[str, Any]:
    if not attrs:
        return {}
    safe: dict[str, Any] = {}
    for k, v in attrs.items():
        if k not in _SAFE_ATTR_KEYS:
            continue
        if isinstance(v, (bool, int, float)) or isinstance(v, str) and len(v) <= 64:
            safe[k] = v
        elif (
            isinstance(v, list)
            and len(v) <= 8
            and all(isinstance(i, str) and len(i) <= 32 for i in v)
        ):
            safe[k] = list(v)
    return safe


class Tracer:
    """Bounded in-memory distributed trace span buffer (zero external collector required)."""

    def __init__(self, limit: int = 256) -> None:
        self._spans: deque[dict[str, Any]] = deque(maxlen=limit)
        self._lock = Lock()

    def record(
        self,
        *,
        trace_id: str,
        name: str,
        elapsed_ms: float,
        parent_span_id: str | None = None,
        span_id: str | None = None,
        status: str = "ok",
        attributes: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sid = span_id or secrets.token_hex(8)
        span = {
            "trace_id": trace_id[:32],
            "span_id": sid,
            "parent_span_id": parent_span_id,
            "name": name[:64],
            "status": status if status in ("ok", "error", "cancelled") else "ok",
            "elapsed_ms": round(max(0.0, float(elapsed_ms)), 2),
            "timestamp_ms": round(time.time() * 1000),
            "attributes": _sanitize_attrs(attributes),
        }
        with self._lock:
            self._spans.append(span)
        return span

    @contextmanager
    def span(
        self,
        name: str,
        *,
        trace_id: str | None = None,
        parent_span_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        tid = trace_id or secrets.token_hex(16)
        sid = secrets.token_hex(8)
        started = time.perf_counter()
        status = "ok"
        ctx = {
            "trace_id": tid,
            "span_id": sid,
            "parent_span_id": parent_span_id,
            "attributes": dict(attributes or {}),
        }
        try:
            yield ctx
        except Exception:
            status = "error"
            raise
        finally:
            self.record(
                trace_id=tid,
                span_id=sid,
                parent_span_id=parent_span_id,
                name=name,
                elapsed_ms=(time.perf_counter() - started) * 1000,
                status=status,
                attributes=ctx["attributes"],
            )

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(256, int(limit)))
        with self._lock:
            items = list(self._spans)
        return items[-safe_limit:][::-1]
