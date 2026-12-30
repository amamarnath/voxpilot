from fastapi.testclient import TestClient

from scripts.replay_failure import run
from tests.test_api import ORIGIN, new, turn
from tests.test_socket import HELLO, socket
from voxpilot.api.app import create_app


def test_lost_reply_recovered():
    assert run() == {"booking": "fri10", "receipt_recovered": True, "version": 2}


def test_audio_reconnect_keeps_booking_receipt():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        call = new(c).json()["call_id"]
        turn(c, call, "p", 0, "Friday 10 AM")
        receipt = turn(c, call, "c", 1, "yes").json()
        path = f"/v1/calls/{call}/audio"
        with socket(c, path) as ws:
            ws.send_json(HELLO)
            first = ws.receive_json()
        with socket(c, path) as ws:
            ws.send_json(HELLO)
            second = ws.receive_json()
        assert first["input_epoch"] != second["input_epoch"]
        assert turn(c, call, "c", 1, "yes").json() == receipt
