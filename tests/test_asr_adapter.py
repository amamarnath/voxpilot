import struct
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from evaluation.score_asr import score
from tests.test_api import ORIGIN, new
from tests.test_socket import HELLO, socket
from voxpilot.api.app import create_app
from voxpilot.audio.protocol import INPUT, Frame
from voxpilot.audio.recognition import RecognitionError, validated
from voxpilot.audio.segmenter import Utterances
from voxpilot.config import Settings
from voxpilot.languages.normalize import normalize_slot


def test_validation_and_uncertainty():
    v = {
        "text": "yes",
        "language": "en",
        "confidence": 0.4,
        "uncertain": True,
        "model": "fixture",
        "elapsed_ms": 10,
    }
    assert validated(v).uncertain
    for x in (
        {**v, "confidence": float("nan")},
        {**v, "uncertain": "true"},
        {**v, "text": "x" * 2001},
    ):
        with pytest.raises(RecognitionError):
            validated(x)


def test_segmenter_preroll_and_silence():
    s = Utterances()
    quiet = bytes(640)
    loud = struct.pack("<320h", *([500] * 320))
    for _ in range(9):
        assert s.feed(quiet) == (None, None)
    assert s.feed(loud) == ("start", None)
    for _ in range(22):
        assert s.feed(quiet) == (None, None)
    event, pcm = s.feed(quiet)
    assert event == "end" and len(pcm) == 33 * 640
    for _ in range(30):
        assert s.feed(quiet) == (None, None)


def test_long_utterance_aborts():
    s = Utterances()
    loud = struct.pack("<320h", *([500] * 320))
    assert s.feed(loud)[0] == "start"
    result = None
    for _ in range(599):
        result = s.feed(loud)
    assert result == ("truncated", None)


def test_normalized_date_time_without_guessing():
    now = datetime(2027, 1, 7, 0, 0, tzinfo=UTC)
    assert normalize_slot("Friday at ten AM", now).exact_time == "10:00"
    assert normalize_slot("Saturday morning ku change pannunga", now).ambiguity
    assert normalize_slot("Saturday kaalaila pathu mani", now).exact_time == "10:00"
    ta = "\u0b9a\u0ba9\u0bbf\u0b95\u0bcd\u0b95\u0bbf\u0bb4\u0bae\u0bc8 \u0b95\u0bbe\u0bb2\u0bc8 10"
    assert normalize_slot(ta, now).exact_time == "10:00"
    assert normalize_slot("Friday 10:30 AM", now).ambiguity
    assert normalize_slot("tomorrow 3 PM", now).date == "2027-01-08"


def test_evaluation_missing_not_counted():
    rows = [
        {"language": "ta", "reference": "one"},
        {"language": "en", "reference": "one two", "transcript": "one three"},
    ]
    scored = score(rows)
    assert scored["ta"]["samples"] == 0 and scored["ta"]["wer"] is None
    assert scored["en"]["wer"] == 0.5


def test_fake_speech_final_never_changes_booking():
    class Fake:
        async def recognize(self, pcm, language=None):
            return validated(
                {
                    "text": "yes",
                    "language": "en",
                    "confidence": 0.9,
                    "uncertain": False,
                    "model": "controlled-fixture",
                    "elapsed_ms": 1.0,
                }
            )

        async def close(self):
            pass

    app = create_app(Settings(stt="local"))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        app.state.recognizer = Fake()
        call = new(c).json()["call_id"]
        c.post(
            f"/v1/calls/{call}/turns", json={"event_id": "t1", "version": 0, "text": "Friday 10 AM"}
        ).raise_for_status()
        with socket(c, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            epoch = ws.receive_json()["input_epoch"]
            loud = struct.pack("<320h", *([500] * 320))
            ws.send_bytes(Frame(INPUT, epoch, 0, loud).pack())
            assert ws.receive_json()["type"] == "speech.start"
            assert ws.receive_json()["type"] == "frame.ack"
            for n in range(1, 24):
                ws.send_bytes(Frame(INPUT, epoch, n, bytes(640)).pack())
                if n == 23:
                    assert ws.receive_json()["type"] == "speech.end"
                assert ws.receive_json()["type"] == "frame.ack"
            result = ws.receive_json()
            assert result["type"] == "transcript.final" and result["text"] == "yes"
            assert result["requires_review"] is True
        state = c.get(f"/v1/calls/{call}").json()
        assert state["booking"] is None and state["pending"] == "fri10"


def test_opt_in_voice_requires_current_finished_readback():
    class Fake:
        def __init__(self):
            self.phrases = iter(["Friday 10 AM", "yes", "yes"])

        async def recognize(self, pcm, language=None):
            return validated(
                {
                    "text": next(self.phrases),
                    "language": "en",
                    "confidence": 0.9,
                    "uncertain": False,
                    "model": "controlled-fixture",
                    "elapsed_ms": 1.0,
                }
            )

        async def close(self):
            pass

    app = create_app(Settings(stt="local"))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        app.state.recognizer = Fake()
        call = new(c).json()["call_id"]
        with socket(c, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            epoch = ws.receive_json()["input_epoch"]
            ws.send_json({"type": "voice.auto", "enabled": True})
            assert ws.receive_json()["enabled"] is True
            sequence = 0

            def utterance():
                nonlocal sequence
                loud = struct.pack("<320h", *([500] * 320))
                ws.send_bytes(Frame(INPUT, epoch, sequence, loud).pack())
                sequence += 1
                while ws.receive_json()["type"] != "frame.ack":
                    pass
                for n in range(23):
                    ws.send_bytes(Frame(INPUT, epoch, sequence, bytes(640)).pack())
                    sequence += 1
                    while ws.receive_json()["type"] != "frame.ack":
                        pass
                return ws.receive_json()

            first = utterance()
            assert first["requires_review"] is False
            state = ws.receive_json()["state"]
            assert state["pending"] == "fri10" and state["booking"] is None
            started = ws.receive_json()
            assert started["type"] == "reply.start"
            # No completion acknowledgement: a spoken yes cannot write.
            second = utterance()
            assert second["requires_review"] is True and not second["voice_confirmation_ready"]
            assert c.get(f"/v1/calls/{call}").json()["booking"] is None
            ws.send_json({"type": "reply.read"})
            fresh = ws.receive_json()
            assert fresh["type"] == "reply.start"
            ws.send_json(
                {"type": "reply.ack", "epoch": fresh["playback_epoch"], "version": fresh["version"]}
            )
            assert ws.receive_json()["accepted"]
            third = utterance()
            assert third["requires_review"] is False and third["voice_confirmation_ready"]
            state = ws.receive_json()["state"]
            assert state["booking"] == "fri10"
            assert ws.receive_json()["type"] == "reply.start"
