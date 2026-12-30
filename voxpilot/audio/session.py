"""One connection per call; epochs prevent old frames crossing reconnects."""

from dataclasses import dataclass, field
from secrets import token_urlsafe
from threading import Lock

from .buffers import Frames
from .protocol import Frame, ProtocolError


@dataclass
class Stream:
    call_id: str
    stream_id: str
    input_epoch: int
    playback_epoch: int
    next_sequence: int = 0
    frames_received: int = 0
    payload_bytes: int = 0
    gaps: int = 0
    input_queue: Frames = field(default_factory=Frames)
    output_queue: Frames = field(default_factory=Frames)

    def accept(self, data):
        frame = Frame.unpack(data)
        if frame.epoch != self.input_epoch:
            raise ProtocolError("STALE_EPOCH")
        if frame.sequence < self.next_sequence:
            raise ProtocolError("DUPLICATE_FRAME")
        if frame.sequence > self.next_sequence:
            self.gaps += 1
            raise ProtocolError("SEQUENCE_GAP")
        self.input_queue.push(frame)
        self.next_sequence += 1
        self.frames_received += 1
        self.payload_bytes += len(frame.payload)
        return frame

    def reset(self, epoch):
        self.input_queue.clear()
        self.input_epoch, self.next_sequence = epoch, 0

    def cancel(self, epoch):
        self.output_queue.clear()
        self.playback_epoch = epoch

    def summary(self):
        return {
            "frames": self.frames_received,
            "payload_bytes": self.payload_bytes,
            "gaps": self.gaps,
        }


class Streams:
    def __init__(self, limit=4):
        self._lock = Lock()
        self._counter = 0
        self._active = {}
        self.limit = limit

    def epoch(self):
        with self._lock:
            self._counter += 1
            return self._counter

    def acquire(self, call_id):
        with self._lock:
            if call_id in self._active:
                raise ProtocolError("ALREADY_CONNECTED")
            if len(self._active) >= self.limit:
                raise ProtocolError("STREAM_LIMIT")
            self._counter += 2
            stream = Stream(call_id, token_urlsafe(16), self._counter - 1, self._counter)
            self._active[call_id] = stream
            return stream

    def release(self, stream):
        with self._lock:
            if self._active.get(stream.call_id) is stream:
                stream.input_queue.clear()
                stream.output_queue.clear()
                del self._active[stream.call_id]
