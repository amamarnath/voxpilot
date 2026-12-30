"""Real synthetic audio through local recognizer, LangGraph, PCM replies and booking."""

import argparse
import json
import math
import random
import struct
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from evaluation.sapi import sapi_pcm
from tests.test_api import ORIGIN, new
from tests.test_socket import HELLO, socket
from voxpilot.api.app import create_app
from voxpilot.audio.protocol import INPUT, OUTPUT, Frame
from voxpilot.calendar import ZONE
from voxpilot.config import Settings


def noisy(pcm, snr):
    if snr is None:
        return pcm
    values = struct.unpack("<" + "h" * (len(pcm) // 2), pcm)
    rms = math.sqrt(sum(x * x for x in values) / len(values))
    std = rms / (10 ** (snr / 20))
    rng = random.Random(42)
    out = [max(-32768, min(32767, round(x + rng.gauss(0, std)))) for x in values]
    return struct.pack("<" + "h" * len(out), *out)


def run(service=False, snr=None):
    expected = "sat10"
    proposal = "Saturday morning"
    if service:
        now = datetime.now(ZONE)
        day = next(
            d for d in (now.date() + timedelta(days=i) for i in range(1, 7)) if d.weekday() != 6
        )
        proposal = day.strftime("%A") + " at ten AM"
        expected = day.isoformat() + "T10:00~standard"
    phrases = [("proposal", proposal), ("confirmation", "yes please")]
    audio = [(stage, text, noisy(sapi_pcm(text), snr)) for stage, text in phrases]
    app = create_app(
        Settings(
            profile="local",
            provider="rules",
            allow_external=False,
            stt="local",
            tts="espeak",
            schedule_mode="service" if service else "demo",
        )
    )
    report = {
        "mode": "real_local_synthetic_voice_websocket",
        "expected": expected,
        "noise_snr_db": snr,
        "schedule_mode": "service" if service else "demo",
        "stages": [],
        "booking": None,
    }
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        call = new(client).json()["call_id"]
        with socket(client, f"/v1/calls/{call}/audio") as ws:
            ws.send_json({**HELLO, "recognition_language": "en"})
            hello = ws.receive_json()
            epoch = hello["input_epoch"]
            ws.send_json({"type": "voice.auto", "enabled": True})
            assert ws.receive_json()["enabled"]
            sequence = 0
            for stage, text, pcm in audio:
                padded = bytes(640 * 10) + pcm + bytes((-len(pcm)) % 640) + bytes(640 * 30)
                ended = False
                for pos in range(0, len(padded), 640):
                    ws.send_bytes(Frame(INPUT, epoch, sequence, padded[pos : pos + 640]).pack())
                    sequence += 1
                    while True:
                        event = ws.receive_json()
                        if event["type"] == "speech.end":
                            ended = True
                        if event["type"] == "frame.ack":
                            break
                    if ended:
                        break
                if not ended:
                    report["stages"].append(
                        {"stage": stage, "reference": text, "error": "No utterance detected"}
                    )
                    break
                transcript = ws.receive_json()
                row = {
                    "stage": stage,
                    "reference": text,
                    "transcript": transcript.get("text"),
                    "requires_review": transcript.get("requires_review"),
                    "recognition_ms": transcript.get("elapsed_ms"),
                }
                report["stages"].append(row)
                if transcript.get("requires_review") is not False:
                    break
                state = ws.receive_json()["state"]
                row["pending"] = state["pending"]
                row["booking"] = state["booking"]
                started = ws.receive_json()
                assert started["type"] == "reply.start" and started["mode"] == "pcm"
                total = 0
                while True:
                    msg = ws.receive()
                    if msg.get("bytes"):
                        frame = Frame.unpack(msg["bytes"], OUTPUT)
                        assert frame.epoch == started["playback_epoch"]
                        if total == 0:
                            ws.send_json(
                                {
                                    "type": "reply.first",
                                    "epoch": started["playback_epoch"],
                                    "version": started["version"],
                                }
                            )
                        total += len(frame.payload)
                    elif msg.get("text") and json.loads(msg["text"])["type"] == "reply.end":
                        break
                row["reply_bytes"] = total
                ws.send_json(
                    {
                        "type": "reply.ack",
                        "epoch": started["playback_epoch"],
                        "version": started["version"],
                    }
                )
                row["readback_acknowledged"] = ws.receive_json()["accepted"]
            report["booking"] = client.get(f"/v1/calls/{call}").json()["booking"]
    report["passed"] = report["booking"] == report["expected"]
    report["runtime_latency"] = app.state.telemetry.latency_summary()
    report["latency_note"] = (
        "Synthetic receiver acknowledgement only; not acoustic human speech latency."
    )
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--service-calendar", action="store_true")
    p.add_argument("--snr", type=float, choices=[10.0, 15.0, 20.0])
    args = p.parse_args()
    result = run(args.service_calendar, args.snr)
    name = "voice_e2e_service" if args.service_calendar else "voice_e2e"
    if args.snr is not None:
        name += "_noise" + str(int(args.snr))
    Path("reports", name + ".json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
