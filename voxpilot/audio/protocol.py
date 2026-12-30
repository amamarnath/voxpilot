"""Versioned PCM framing; 20ms mono signed PCM16 little endian."""

import struct
from dataclasses import dataclass

HEADER = struct.Struct("<2sBBII")
MAGIC = b"VP"
VERSION = 1
INPUT = 1
OUTPUT = 2
PAYLOAD = {INPUT: 640, OUTPUT: 960}
RATES = {INPUT: 16000, OUTPUT: 24000}


class ProtocolError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Frame:
    direction: int
    epoch: int
    sequence: int
    payload: bytes

    def pack(self):
        if self.direction not in PAYLOAD or len(self.payload) != PAYLOAD[self.direction]:
            raise ProtocolError("BAD_LENGTH")
        if not 0 <= self.epoch <= 0xFFFFFFFF or not 0 <= self.sequence <= 0xFFFFFFFF:
            raise ProtocolError("BAD_HEADER")
        return HEADER.pack(MAGIC, VERSION, self.direction, self.epoch, self.sequence) + self.payload

    @classmethod
    def unpack(cls, data, expected_direction=INPUT):
        if len(data) < HEADER.size:
            raise ProtocolError("BAD_LENGTH")
        magic, version, direction, epoch, seq = HEADER.unpack_from(data)
        if magic != MAGIC or version != VERSION or direction != expected_direction:
            raise ProtocolError("BAD_HEADER")
        payload = data[HEADER.size :]
        if len(payload) != PAYLOAD[direction]:
            raise ProtocolError("BAD_LENGTH")
        return cls(direction, epoch, seq, payload)
