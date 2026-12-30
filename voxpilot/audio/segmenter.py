"""Conservative energy gate for streaming; worker applies actual Silero VAD."""

import math
import struct
from collections import deque


class Utterances:
    def __init__(self, threshold=140, adaptive=True):
        self.threshold = threshold
        self.adaptive = adaptive
        self.noise_floor = min(90.0, float(threshold) * 0.5)
        self.pre = deque(maxlen=10)  # 200ms
        self.active = []
        self.silence = 0
        self.started = False

    def clear(self):
        self.pre.clear()
        self.active.clear()
        self.silence = 0
        self.started = False

    @property
    def effective_threshold(self):
        if not self.adaptive:
            return float(self.threshold)
        # Keep the adaptive ceiling gentle (max 220) so quiet laptop mics never get locked out.
        return max(float(self.threshold), min(220.0, self.noise_floor * 1.6))

    def feed(self, pcm):
        if len(pcm) != 640:
            raise ValueError("expected 20ms PCM")
        samples = struct.unpack("<320h", pcm)
        energy = math.sqrt(sum(v * v for v in samples) / 320)
        loud = energy >= self.effective_threshold
        if not self.started:
            if not loud and self.adaptive:
                self.noise_floor = 0.94 * self.noise_floor + 0.06 * min(energy, 140.0)
            self.pre.append(pcm)
            if loud:
                self.active = list(self.pre)
                self.pre.clear()
                self.started = True
                self.silence = 0
                return "start", None
            return None, None
        self.active.append(pcm)
        self.silence = 0 if loud else self.silence + 1
        if len(self.active) >= 600:
            self.clear()
            return "truncated", None
        if self.silence >= 23:
            data = b"".join(self.active)
            self.clear()
            return "end", data
        return None, None
