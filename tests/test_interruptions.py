from scripts.replay_interrupt import replay
from voxpilot.audio.interruptions import VoiceGate
from voxpilot.audio.turns import VoiceTurns


def test_three_late_chunks_and_stale_confirmation():
    assert replay(3) == 3


def test_ack_binds_epoch_and_revision():
    gate = VoiceGate()
    gate.start(4, 7)
    assert not gate.can_confirm(4, 7)
    assert not gate.acknowledge(3, 7)
    assert not gate.acknowledge(4, 6)
    assert gate.acknowledge(4, 7)
    assert gate.can_confirm(4, 7)
    gate.interrupt(5)
    assert not gate.can_confirm(4, 7)
    assert not gate.acknowledge(4, 7)


def test_speech_after_complete_question_only():
    turns = VoiceTurns()
    turns.readback(1, {"version": 0, "reply": "Book?", "language": "en"})
    assert not turns.speech_start(1, 0, 2)
    turns.readback(3, {"version": 1, "reply": "Saturday?", "language": "mix"})
    assert turns.acknowledge(3, 1)
    assert turns.speech_start(3, 1, 4)
    assert not turns.gate.can_confirm(3, 1)


def test_readback_socket_requires_exact_revision_and_epoch():
    from fastapi.testclient import TestClient

    from tests.test_api import ORIGIN, new, turn
    from tests.test_socket import HELLO, socket
    from voxpilot.api.app import create_app

    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        call = new(c).json()["call_id"]
        turn(c, call, "t", 0, "Friday 10 AM")
        with socket(c, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            ws.receive_json()
            ws.send_json({"type": "reply.read"})
            reply = ws.receive_json()
            assert (reply["type"], reply["version"], reply["mode"]) == ("reply.start", 1, "browser")
            ack = {"type": "reply.ack", "epoch": reply["playback_epoch"], "version": 0}
            ws.send_json(ack)
            assert not ws.receive_json()["accepted"]
            ack["version"] = 1
            ws.send_json(ack)
            assert ws.receive_json()["accepted"]
            ws.send_json({"type": "reply.cancel"})
            assert ws.receive_json()["type"] == "reply.cancel"
            ws.send_json(ack)
            assert not ws.receive_json()["accepted"]
        assert c.get(f"/v1/calls/{call}").json()["booking"] is None
