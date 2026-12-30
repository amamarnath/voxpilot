"""Bounded process-local provider circuit breaker and concurrency bulkhead."""

from threading import BoundedSemaphore, Lock
from time import monotonic


class ProviderBusy(Exception):
    """No provider request was attempted."""


class ProviderGate:
    def __init__(self, *, capacity=2, threshold=3, cooldown=30, clock=monotonic):
        self.slots = BoundedSemaphore(capacity)
        self.lock = Lock()
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.failures = 0
        self.open_until = None
        self.probing = False
        self.generation = 0
        self.rejected = 0

    def run(self, operation):
        if not self.slots.acquire(blocking=False):
            with self.lock:
                self.rejected += 1
            raise ProviderBusy("Provider capacity reached.")
        probe = False
        try:
            with self.lock:
                if self.open_until is not None:
                    if self.clock() < self.open_until or self.probing:
                        self.rejected += 1
                        raise ProviderBusy("Provider circuit open.")
                    self.probing = probe = True
                generation = self.generation
            try:
                value = operation()
            except Exception:
                with self.lock:
                    if self.generation == generation:
                        self.failures += 1
                        if probe or self.failures >= self.threshold:
                            self.open_until = self.clock() + self.cooldown
                            self.probing = False
                            self.generation += 1
                raise
            with self.lock:
                if self.generation == generation:
                    self.failures = 0
                    self.open_until = None
                    self.probing = False
            return value
        finally:
            self.slots.release()

    def status(self):
        with self.lock:
            return {
                "circuit": (
                    "closed"
                    if self.open_until is None
                    else "half_open"
                    if self.clock() >= self.open_until
                    else "open"
                ),
                "consecutive_failures": self.failures,
                "rejected_requests": self.rejected,
            }
