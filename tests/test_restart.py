from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new, turn
from tests.test_customers import login, prepared


def test_durable_booking_and_preference(tmp_path):
    path = tmp_path / "persistent.sqlite"
    with TestClient(prepared(path), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        login(c).raise_for_status()
        call = new(c).json()["call_id"]
        turn(c, call, "p", 0, "Saturday 10 AM")
        receipt = turn(c, call, "c", 1, "yes").json()
        c.put("/v1/me/preferences", json={"language": "mix", "consent": True}).raise_for_status()
        cookies = dict(c.cookies)
    with TestClient(
        prepared(path), base_url=ORIGIN, headers={"Origin": ORIGIN}, cookies=cookies
    ) as c:
        assert new(c).json()["call_id"] == call
        assert c.get(f"/v1/calls/{call}").json()["booking"] == "sat10"
        assert turn(c, call, "c", 1, "yes").json() == receipt
        assert c.get("/v1/me/preferences").json()["preference"]["language"] == "mix"
