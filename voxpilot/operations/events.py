"""Bounded async pub/sub event bus for live operator SSE streams."""

from __future__ import annotations

import asyncio
import json
import time
from threading import Lock
from typing import Any

_ALLOWED_TYPES = frozenset(
    {
        "call.turn",
        "audio.speech_start",
        "audio.transcript",
        "audio.barge_in",
        "audio.quality_warning",
        "handoff.enqueued",
        "system.heartbeat",
    }
)


class EventBus:
    """Broadcast redacted operational events without blocking voice turns."""

    def __init__(self, max_queue: int = 64, max_subscribers: int = 16) -> None:
        self.max_queue = max_queue
        self.max_subscribers = max_subscribers
        self._lock = Lock()
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()
        self._seq = 0

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]] | None:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self.max_queue)
        entry = (loop, q)
        with self._lock:
            if len(self._subs) >= self.max_subscribers:
                return None
            self._subs.add(entry)
        return entry

    def unsubscribe(
        self, entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]
    ) -> None:
        with self._lock:
            self._subs.discard(entry)

    @staticmethod
    def _push_nowait(q: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass

    def publish(self, event_type: str, **fields: Any) -> dict[str, Any] | None:
        if event_type not in _ALLOWED_TYPES:
            return None
        safe_fields: dict[str, Any] = {}
        for k, v in fields.items():
            # Never emit raw transcripts, audio, or credentials on the operator stream.
            if k in {"text", "transcript", "pcm", "audio", "password", "token", "secret"}:
                continue
            if isinstance(v, (bool, int, float, type(None))) or isinstance(v, str) and len(v) <= 64:
                safe_fields[k] = v
            elif (
                isinstance(v, list)
                and len(v) <= 8
                and all(isinstance(i, str) and len(i) <= 32 for i in v)
            ):
                safe_fields[k] = list(v)
        with self._lock:
            self._seq += 1
            payload = {
                "id": self._seq,
                "type": event_type,
                "timestamp_ms": round(time.time() * 1000),
                **safe_fields,
            }
            subs = list(self._subs)
        for loop, q in subs:
            if not loop.is_closed():
                loop.call_soon_threadsafe(self._push_nowait, q, payload)
        return payload


def format_sse(payload: dict[str, Any]) -> str:
    return (
        f"id: {payload.get('id', 0)}\n"
        f"event: {payload.get('type', 'message')}\n"
        f"data: {json.dumps(payload, separators=(',', ':'))}\n\n"
    )
