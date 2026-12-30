"""Actual synthetic local PCM; no microphone or speaker use."""

import json
import os
from pathlib import Path

import pytest

from voxpilot.audio.synthesis import Espeak


@pytest.mark.skipif(
    os.environ.get("VOXPILOT_REAL_TTS") != "1", reason="local synthesizer smoke not requested"
)
def test_portable_real_tts():
    source = Espeak()
    rows = [
        json.loads(line)
        for line in Path("evaluation/speech_manifest.example.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    for row in rows:
        pcm = source.synthesize(row["reference"], row["language"])
        assert len(pcm) > 960 and len(pcm) % 2 == 0 and any(pcm)


@pytest.mark.skipif(
    os.environ.get("VOXPILOT_REAL_TTS") != "1", reason="local synthesizer smoke not requested"
)
def test_real_server_pcm_stream():
    from fastapi.testclient import TestClient

    from tests.test_api import ORIGIN, new
    from tests.test_socket import HELLO, socket
    from voxpilot.api.app import create_app
    from voxpilot.audio.protocol import OUTPUT, Frame
    from voxpilot.config import Settings

    app = create_app(Settings(tts="espeak"))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        call = new(client).json()["call_id"]
        reply = client.post(
            f"/v1/calls/{call}/turns", json={"event_id": "p", "version": 0, "text": "Friday 10 AM"}
        ).json()
        with socket(client, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            assert ws.receive_json()["type"] == "hello"
            ws.send_json({"type": "reply.read"})
            msg = ws.receive_json()
            assert msg["mode"] == "pcm"
            packet = Frame.unpack(ws.receive_bytes(), OUTPUT)
            assert packet.epoch == msg["playback_epoch"] and len(packet.payload) == 960
            ws.send_json({"type": "reply.cancel"})
            while True:
                received = ws.receive()
                if received.get("text"):
                    event = json.loads(received["text"])
                    if event["type"] == "reply.cancel":
                        break
            assert reply["pending"] == "fri10"
