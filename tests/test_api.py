import pytest
from fastapi.testclient import TestClient

from voxpilot.api.app import create_app
from voxpilot.config import Settings

ORIGIN = "http://127.0.0.1:8012"


@pytest.fixture
def client():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        yield c


def new(c, **data):
    response = c.post("/v1/calls", json=data)
    assert response.status_code == 201
    return response


def turn(c, call_id, event, version, text):
    return c.post(
        f"/v1/calls/{call_id}/turns", json={"event_id": event, "version": version, "text": text}
    )


def test_health(client):
    assert client.get("/health").json() == {
        "status": "ok",
        "mode": "simulation",
        "timezone": "Asia/Kolkata",
    }


def test_guided_correction_and_replay(client):
    created = new(client)
    cookie = created.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    call = created.json()["call_id"]
    first = turn(client, call, "one", 0, "Friday 10 AM").json()
    assert (first["version"], first["code"], first["pending"], first["booking"]) == (
        1,
        "ASK_BOOK",
        "fri10",
        None,
    )
    second = turn(client, call, "two", 1, "Wait, Saturday morning ku change pannunga.").json()
    assert (second["version"], second["language"], second["pending"]) == (2, "mix", "sat10")
    assert turn(client, call, "stale", 1, "yes").status_code == 409
    third = turn(client, call, "three", 2, "\u0b9a\u0bb0\u0bbf").json()
    assert (third["code"], third["booking"], third["language"]) == ("BOOKED", "sat10", "ta")
    assert turn(client, call, "three", 2, "\u0b9a\u0bb0\u0bbf").json() == third
    assert turn(client, call, "three", 2, "no").status_code == 409
    assert client.get(f"/v1/calls/{call}").json() == third


def test_decline_preserves_booking(client):
    call = new(client).json()["call_id"]
    turn(client, call, "one", 0, "Friday 10 AM")
    turn(client, call, "two", 1, "yes")
    assert turn(client, call, "three", 2, "Saturday 3 PM").json()["booking"] == "fri10"
    assert turn(client, call, "four", 3, "no").json()["booking"] == "fri10"


def test_language_recovery(client):
    result = new(client, preferred_language="ta").json()
    assert result["language"] == "ta"
    assert client.get("/v1/calls/" + result["call_id"]).json() == result


@pytest.mark.parametrize(
    "payload",
    [
        {"event_id": "x", "version": True, "text": "yes"},
        {"event_id": "x!", "version": 0, "text": "yes"},
        {"event_id": "x", "version": 0, "text": "x" * 241},
        {"event_id": "x", "version": 0, "text": "yes", "shop": "other"},
        {"event_id": "x", "version": 0, "text": " "},
    ],
)
def test_invalid_turn(client, payload):
    call = new(client).json()["call_id"]
    result = client.post(f"/v1/calls/{call}/turns", json=payload)
    assert result.status_code == 422
    assert result.json()["error"]["code"] == "INVALID_INPUT"
    assert client.get(f"/v1/calls/{call}").json()["version"] == 0


def test_origin_size_and_media(client):
    assert client.get("/health", headers={"Host": "evil.test"}).status_code == 403
    assert (
        client.post("/v1/calls", json={}, headers={"Origin": "https://evil.test"}).status_code
        == 403
    )
    assert (
        client.post("/v1/calls", content="{}", headers={"Content-Type": "text/plain"}).status_code
        == 415
    )
    assert client.post("/v1/calls", json={"text": "x" * 5000}).status_code == 413


def test_session_limit():
    with TestClient(
        create_app(Settings(max_calls_per_session=1)), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as c:
        new(c)
        assert c.post("/v1/calls", json={}).status_code == 429
