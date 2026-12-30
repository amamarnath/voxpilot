"""Send deterministic zero/low tone PCM over the actual local WebSocket."""

import argparse
import asyncio
import json
import math
import struct

import httpx
import websockets

from voxpilot.audio.protocol import INPUT, Frame


async def probe(base, seconds, sample_rate):
    if seconds <= 0 or seconds > 12 or sample_rate != 16000:
        raise ValueError("Use 1-12 seconds of 16k PCM.")
    with httpx.Client(base_url=base, headers={"Origin": base}, timeout=10) as client:
        call = client.post("/v1/calls", json={}).raise_for_status().json()["call_id"]
        cookie = client.cookies.get("voxpilot_session")
    target = base.replace("http://", "ws://", 1).replace("https://", "wss://", 1)
    async with websockets.connect(
        f"{target}/v1/calls/{call}/audio",
        origin=base,
        additional_headers={"Cookie": f"voxpilot_session={cookie}"},
        open_timeout=10,
    ) as socket:
        await socket.send(
            json.dumps({"type": "hello", "version": 1, "input_rate": 16000, "output_rate": 24000})
        )
        hello = json.loads(await socket.recv())
        assert hello["type"] == "hello"
        samples = struct.pack(
            "<320h", *(int(1000 * math.sin(2 * math.pi * 440 * i / 16000)) for i in range(320))
        )
        for seq in range(seconds * 50):
            await socket.send(Frame(INPUT, hello["input_epoch"], seq, samples).pack())
            ack = json.loads(await socket.recv())
            assert (ack["type"], ack["sequence"]) == ("frame.ack", seq)
        await socket.send(json.dumps({"type": "stream.end"}))
        result = json.loads(await socket.recv())
        assert result["frames"] == seconds * 50 and result["payload_bytes"] == seconds * 32000
        assert result["gaps"] == 0
        print(
            "Synthetic PCM transport passed:",
            result["frames"],
            "frames,",
            result["payload_bytes"],
            "payload bytes.",
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8012")
    parser.add_argument("--seconds", type=int, default=2)
    parser.add_argument("--sample-rate", type=int, default=16000)
    args = parser.parse_args()
    asyncio.run(probe(args.base, args.seconds, args.sample_rate))


if __name__ == "__main__":
    main()
