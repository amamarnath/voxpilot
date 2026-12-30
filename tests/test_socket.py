import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.test_api import ORIGIN, new
from voxpilot.api.app import create_app
from voxpilot.audio.protocol import INPUT, Frame

HELLO = {"type": "hello", "version": 1, "input_rate": 16000, "output_rate": 24000}


def frame(epoch, n):
    return Frame(INPUT, epoch, n, b"\0" * 640).pack()


def socket(c, path, origin=ORIGIN):
    headers = {"Origin": origin, "Host": "127.0.0.1:8012"}
    token = c.cookies.get("voxpilot_session")
    if token:
        headers["Cookie"] = f"voxpilot_session={token}"
    return c.websocket_connect("ws://127.0.0.1:8012" + path, headers=headers)


def test_ws_frames_and_reconnection():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        call = new(c).json()["call_id"]
        path = f"/v1/calls/{call}/audio"
        with socket(c, path) as ws:
            ws.send_json(HELLO)
            hello = ws.receive_json()
            epoch = hello["input_epoch"]
            assert hello["type"] == "hello"
            with pytest.raises(WebSocketDisconnect), socket(c, path):
                pass
            ws.send_bytes(frame(epoch, 0))
            assert ws.receive_json()["sequence"] == 0
            ws.send_bytes(frame(epoch, 0))
            assert ws.receive_json()["code"] == "DUPLICATE_FRAME"
            ws.send_bytes(b"bad")
            assert ws.receive_json()["code"] == "BAD_LENGTH"
            ws.send_bytes(frame(epoch, 2))
            gap = ws.receive_json()
            assert gap["code"] == "SEQUENCE_GAP" and gap["epoch"] != epoch
            ws.send_bytes(frame(epoch, 1))
            assert ws.receive_json()["code"] == "STALE_EPOCH"
            ws.send_bytes(frame(gap["epoch"], 0))
            assert ws.receive_json()["type"] == "frame.ack"
            ws.send_json({"type": "reply.cancel"})
            assert ws.receive_json()["type"] == "reply.cancel"
            ws.send_json({"type": "stream.end"})
            result = ws.receive_json()
            assert (result["frames"], result["payload_bytes"], result["gaps"]) == (2, 1280, 1)
        with socket(c, path) as ws:
            ws.send_json(HELLO)
            assert ws.receive_json()["input_epoch"] != epoch
        assert c.get(f"/v1/calls/{call}").json()["version"] == 0


def test_socket_origin_and_identity():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        call = new(c).json()["call_id"]
        path = f"/v1/calls/{call}/audio"
        with pytest.raises(WebSocketDisconnect), socket(c, path, "https://evil.test"):
            pass
        c.cookies.clear()
        new(c)
        with pytest.raises(WebSocketDisconnect), socket(c, path):
            pass
        c.cookies.clear()
        with pytest.raises(WebSocketDisconnect), socket(c, path):
            pass


def test_hello_negotiation():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        call = new(c).json()["call_id"]
        with socket(c, f"/v1/calls/{call}/audio") as ws:
            ws.send_json({**HELLO, "input_rate": 8000})
            assert ws.receive_json()["code"] == "BAD_HELLO"
