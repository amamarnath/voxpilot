"""Bounded per-key token bucket rate limiter for API mutation safety."""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from threading import Lock


class TokenBucketLimiter:
    """Thread-safe LRU-bounded token bucket limiter."""

    def __init__(
        self,
        *,
        capacity: float = 30.0,
        refill_per_sec: float = 5.0,
        max_keys: int = 1024,
        clock=time.monotonic,
    ) -> None:
        self.capacity = float(capacity)
        self.refill_per_sec = float(refill_per_sec)
        self.max_keys = int(max_keys)
        self.clock = clock
        self._lock = Lock()
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = float(self.clock())
        with self._lock:
            tokens, last = self._buckets.pop(key, (self.capacity, now))
            elapsed = max(0.0, now - last)
            tokens = min(self.capacity, tokens + elapsed * self.refill_per_sec)
            if tokens >= cost:
                tokens -= cost
                self._buckets[key] = (tokens, now)
                while len(self._buckets) > self.max_keys:
                    self._buckets.popitem(last=False)
                return True, 0
            self._buckets[key] = (tokens, now)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
            deficit = cost - tokens
            retry_after = (
                max(1, math.ceil(deficit / self.refill_per_sec)) if self.refill_per_sec > 0 else 1
            )
            return False, retry_after
