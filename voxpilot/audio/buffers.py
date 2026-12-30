"""Bounded queues reject overload; never concatenate unrelated fragments."""

from collections import deque

from .protocol import ProtocolError


class Frames:
    def __init__(self, limit=25):
        self.limit = limit
        self._frames = deque()

    def push(self, frame):
        if len(self._frames) >= self.limit:
            self.clear()
            raise ProtocolError("QUEUE_OVERFLOW")
        self._frames.append(frame)

    def pop(self):
        return self._frames.popleft()

    def clear(self):
        self._frames.clear()

    def __len__(self):
        return len(self._frames)
