"""Synthetic local LiveKit WebRTC round-trip probe. No microphone, cloud or real book."""

import argparse
import asyncio
import json
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from websockets.asyncio.client import connect

from evaluation.sapi import sapi_pcm
from voxpilot.media.bridge import Bridge, require_loopback


def token(api, key, secret, room, identity):
    return (
        api.AccessToken(key, secret)
        .with_identity(identity)
        .with_ttl(timedelta(minutes=3))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=False,
                room_record=False,
            )
        )
        .to_jwt()
    )


async def run(url, key, secret):
    from livekit import api, rtc

    require_loopback(url)
    origin = "http://127.0.0.1:8012"
    # Dedicated ephemeral fixture account; no real customer identity.
    async with httpx.AsyncClient(base_url=origin, headers={"Origin": origin}, timeout=10) as client:
        login = await client.post(
            "/v1/demo/login", json={"alias": "customer-b", "access_code": "demo-b-8642"}
        )
        login.raise_for_status()
        response = await client.post("/v1/calls", json={})
        response.raise_for_status()
        call = response.json()
        if call["version"] != 0:
            raise RuntimeError("Use a fresh local fixture; never alter existing bookings.")
        cookie = client.cookies.get("voxpilot_session")
        roomname = "vp-" + uuid4().hex
        bridge_room = rtc.Room()
        caller_room = rtc.Room()
        output = rtc.AudioSource(24000, 1, queue_size_ms=200)
        utterance = rtc.AudioSource(16000, 1, queue_size_ms=200)
        remote_audio = 0
        tasks = set()
        async with connect(
            "ws://127.0.0.1:8012/v1/calls/" + call["call_id"] + "/audio",
            origin=origin,
            additional_headers={"Cookie": "voxpilot_session=" + cookie},
            max_size=65536,
        ) as ws:
            bridge = Bridge(ws, output, rtc)
            await bridge.hello(synthetic_hands_free=True)

            async def consume(track):
                stream = rtc.AudioStream(
                    track, sample_rate=16000, num_channels=1, frame_size_ms=20, capacity=25
                )
                try:
                    async for e in stream:
                        await bridge.input(e.frame.data.tobytes())
                finally:
                    await stream.aclose()

            async def listen(track):
                nonlocal remote_audio
                stream = rtc.AudioStream(
                    track, sample_rate=24000, num_channels=1, frame_size_ms=20, capacity=25
                )
                try:
                    async for e in stream:
                        if any(e.frame.data):
                            remote_audio += len(e.frame.data.tobytes())
                finally:
                    await stream.aclose()

            def spawn(coro):
                task = asyncio.create_task(coro)
                tasks.add(task)
                task.add_done_callback(tasks.discard)

            @bridge_room.on("track_subscribed")
            def receive_caller(track, _pub, participant):
                if participant.identity == "synthetic-caller":
                    spawn(consume(track))

            @caller_room.on("track_subscribed")
            def receive_agent(track, _pub, participant):
                if participant.identity == "bridge-agent":
                    spawn(listen(track))

            try:
                await bridge_room.connect(url, token(api, key, secret, roomname, "bridge-agent"))
                await caller_room.connect(
                    url, token(api, key, secret, roomname, "synthetic-caller")
                )
                await bridge_room.local_participant.publish_track(
                    rtc.LocalAudioTrack.create_audio_track("agent", output)
                )
                await caller_room.local_participant.publish_track(
                    rtc.LocalAudioTrack.create_audio_track("synthetic", utterance)
                )
                await asyncio.sleep(1)
                # Use one spoken proposal only. Never send a confirmation in this transport probe.
                pcm = sapi_pcm("Thursday at ten AM")
                pcm = bytes(640 * 10) + pcm + bytes((-len(pcm)) % 640) + bytes(640 * 40)
                for offset in range(0, len(pcm), 640):
                    await utterance.capture_frame(
                        rtc.AudioFrame(
                            data=pcm[offset : offset + 640],
                            sample_rate=16000,
                            num_channels=1,
                            samples_per_channel=320,
                        )
                    )
                    await asyncio.sleep(0.02)
                await utterance.wait_for_playout()
                recognition = await bridge.until("transcript.final")
                if recognition.get("requires_review"):
                    return {
                        "mode": "local_webrtc_synthetic",
                        "passed": False,
                        "transcript": recognition.get("text"),
                        "input_frames": bridge.sent,
                        "booking": None,
                    }
                state = (await bridge.until("voice.state"))["state"]
                await bridge.until("reply.start")
                await bridge.until("reply.end")
                await asyncio.sleep(0.5)
                result = {
                    "mode": "local_webrtc_synthetic",
                    "transcript": recognition.get("text"),
                    "proposal": state["pending"],
                    "booking": state["booking"],
                    "input_frames": bridge.sent,
                    "output_frames": bridge.received,
                    "received_nonzero_pcm_bytes": remote_audio,
                    "passed": bool(state["pending"] and not state["booking"] and remote_audio),
                }
                return result
            finally:
                if bridge.receive_task:
                    bridge.receive_task.cancel()
                    await asyncio.gather(bridge.receive_task, return_exceptions=True)
                await caller_room.disconnect()
                await bridge_room.disconnect()
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)


def main():
    import os

    p = argparse.ArgumentParser()
    p.add_argument("--url", default="ws://127.0.0.1:7880")
    args = p.parse_args()
    # These are local developer credentials, never used for hosted LiveKit.
    key = os.environ.get("VOXPILOT_LIVEKIT_KEY", "devkey")
    secret = os.environ.get("VOXPILOT_LIVEKIT_SECRET", "secret")
    result = asyncio.run(run(args.url, key, secret))
    Path("reports/livekit_transport_smoke.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
