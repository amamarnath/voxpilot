"""Local-only LiveKit media bridge for the existing authenticated VoxPilot socket.

Real speech is never acquired by this module; callers provide an SDK audio track.
The synthetic probe below validates WebRTC media and preserves booking policy.
"""

import asyncio
import json
from urllib.parse import urlsplit

from voxpilot.audio.protocol import INPUT, OUTPUT, Frame


def require_loopback(url):
    u = urlsplit(url)
    if (
        u.scheme not in ("ws", "wss", "http", "https")
        or u.hostname not in ("127.0.0.1", "localhost")
        or u.username
        or u.password
    ):
        raise ValueError("Local media bridge must use loopback endpoints.")
    return url


class Bridge:
    def __init__(self, ws, source, rtc):
        self.ws, self.source, self.rtc = ws, source, rtc
        self.input_epoch = None
        self.sequence = 0
        self.playback_epoch = -1
        self.buffer = bytearray()
        self.events = asyncio.Queue(maxsize=64)
        self.receive_task = None
        self.sent = 0
        self.received = 0

    async def hello(self, synthetic_hands_free=False):
        await self.ws.send(
            json.dumps(
                {
                    "type": "hello",
                    "version": 1,
                    "input_rate": 16000,
                    "output_rate": 24000,
                    "recognition_language": "en",
                }
            )
        )
        hello = json.loads(await self.ws.recv())
        if hello.get("type") != "hello":
            raise RuntimeError("Local voice hello failed")
        if hello.get("speech_mode") != "local":
            raise RuntimeError(
                "Media bridge probe requires local ASR and must not transmit externally"
            )
        self.input_epoch = hello["input_epoch"]
        if synthetic_hands_free:
            await self.ws.send(json.dumps({"type": "voice.auto", "enabled": True}))
            assert json.loads(await self.ws.recv()).get("enabled")
        self.receive_task = asyncio.create_task(self.receive())

    async def input(self, pcm):
        if self.input_epoch is None:
            raise RuntimeError("No negotiated input epoch")
        self.buffer.extend(pcm)
        # SDK is expected to deliver 20-ms chunks. Bound buffer if format changes.
        if len(self.buffer) > 640 * 25:
            raise RuntimeError("Media input overflow")
        while len(self.buffer) >= 640:
            payload = bytes(self.buffer[:640])
            del self.buffer[:640]
            await self.ws.send(Frame(INPUT, self.input_epoch, self.sequence, payload).pack())
            self.sequence += 1
            self.sent += 1

    async def receive(self):
        async for raw in self.ws:
            if isinstance(raw, bytes):
                frame = Frame.unpack(raw, OUTPUT)
                if frame.epoch != self.playback_epoch:
                    continue
                await self.source.capture_frame(
                    self.rtc.AudioFrame(
                        data=frame.payload,
                        sample_rate=24000,
                        num_channels=1,
                        samples_per_channel=480,
                    )
                )
                self.received += 1
                continue
            event = json.loads(raw)
            kind = event.get("type")
            if kind == "reply.start" or kind == "reply.cancel":
                self.source.clear_queue()
                self.playback_epoch = event["playback_epoch"]
            elif kind == "reply.end":
                await self.source.wait_for_playout()
            elif kind == "error" and event.get("epoch") != self.input_epoch:
                self.input_epoch = event["epoch"]
                self.sequence = 0
                self.buffer.clear()
            if kind in ("transcript.final", "voice.state", "reply.start", "reply.end", "error"):
                if self.events.full():
                    raise RuntimeError("Media event backlog")
                self.events.put_nowait(event)

    async def until(self, kind):
        while True:
            event = await asyncio.wait_for(self.events.get(), timeout=30)
            if event.get("type") == "error":
                raise RuntimeError("Local audio event failed: " + str(event.get("code")))
            if event.get("type") == kind:
                return event

    async def acknowledge_synthetic(self, started):
        # Only synthetic probe uses this acknowledgement. A real client must
        # acknowledge actual completed playback through its own room data event.
        await self.ws.send(
            json.dumps(
                {
                    "type": "reply.ack",
                    "epoch": started["playback_epoch"],
                    "version": started["version"],
                }
            )
        )
