from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new, turn
from voxpilot.api.app import create_app


def test_isolation_and_missing_identity():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        call = new(c).json()["call_id"]
        token = c.cookies.get("voxpilot_session")
        turn(c, call, "one", 0, "Friday 10 AM")
        c.cookies.clear()
        assert c.get(f"/v1/calls/{call}").status_code == 401
        assert turn(c, call, "two", 1, "yes").status_code == 401
        other = new(c).json()["call_id"]
        assert c.get(f"/v1/calls/{call}").status_code == 404
        assert turn(c, call, "two", 1, "yes").status_code == 404
        assert turn(c, other, "one", 0, "Friday 10 AM").json()["pending"] == "fri10"
        c.cookies.clear()
        c.cookies.set("voxpilot_session", token)
        assert c.get(f"/v1/calls/{call}").json()["booking"] is None
        assert turn(c, call, "two", 1, "yes").json()["booking"] == "fri10"
        assert c.get(f"/v1/calls/{other}").status_code == 404
