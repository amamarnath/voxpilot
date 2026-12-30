"""Synthetic interruption while actual local PCM readback is still streaming."""

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from evaluation.sapi import sapi_pcm
from tests.test_api import ORIGIN, new, turn
from tests.test_socket import HELLO, socket
from voxpilot.api.app import create_app
from voxpilot.audio.protocol import INPUT, Frame
from voxpilot.config import Settings


def run():
    app = create_app(Settings(profile="local", provider="rules", stt="local", tts="espeak"))
    report = {"mode": "real_local_pcm_interruption_synthetic", "passed": False}
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        call = new(client).json()["call_id"]
        turn(client, call, "proposal", 0, "Friday 10 AM").raise_for_status()
        audio = sapi_pcm("yes please")
        with socket(client, f"/v1/calls/{call}/audio") as ws:
            ws.send_json({**HELLO, "recognition_language": "en"})
            hello = ws.receive_json()
            ws.send_json({"type": "voice.auto", "enabled": True})
            assert ws.receive_json()["enabled"]
            ws.send_json({"type": "reply.read"})
            reply = ws.receive_json()
            assert reply["mode"] == "pcm"
            assert ws.receive().get("bytes")
            t0 = time.perf_counter()
            cancelled = None
            ended = False
            old_bytes = 0
            transcript = None
            steps = bytes(640 * 5) + audio + bytes((-len(audio)) % 640) + bytes(640 * 35)
            for seq, pos in enumerate(range(0, len(steps), 640)):
                ws.send_bytes(Frame(INPUT, hello["input_epoch"], seq, steps[pos:pos+640]).pack())
                while True:
                    packet = ws.receive()
                    if packet.get("bytes"):
                        old_bytes += len(packet["bytes"])
                        continue
                    msg = json.loads(packet["text"])
                    if msg["type"] == "reply.cancel":
                        cancelled = msg["playback_epoch"]
                        report["synthetic_input_to_cancel_ms"] = round(
                            (time.perf_counter() - t0) * 1000, 2
                        )
                    if msg["type"] == "speech.end":
                        ended = True
                    if msg["type"] == "frame.ack":
                        break
                if ended:
                    break
            assert ended and cancelled is not None and cancelled != reply["playback_epoch"]
            while transcript is None:
                packet = ws.receive()
                if packet.get("bytes"):
                    continue
                msg = json.loads(packet["text"])
                if msg["type"] == "transcript.final":
                    transcript = msg
            report["transcript"] = transcript["text"]
            report["requires_review"] = transcript["requires_review"]
            report["confirmation_ready"] = transcript["voice_confirmation_ready"]
            ws.send_json({
                "type": "reply.ack", "epoch": reply["playback_epoch"], "version": reply["version"]
            })
            report["stale_ack_accepted"] = ws.receive_json()["accepted"]
            report["old_pcm_bytes_seen_during_input"] = old_bytes
        state = client.get(f"/v1/calls/{call}").json()
        report["booking"] = state["booking"]
        report["pending"] = state["pending"]
    report["passed"] = (
        report["booking"] is None
        and report["pending"] == "fri10"
        and report["requires_review"]
        and not report["confirmation_ready"]
        and not report["stale_ack_accepted"]
        and "yes" in report["transcript"].casefold()
    )
    report["limit"] = "Fast synthetic PCM injection; not acoustic microphone or speaker latency."
    return report


if __name__ == "__main__":
    result = run()
    Path("reports/voice_interrupt_smoke.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
