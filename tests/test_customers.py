from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new, turn
from voxpilot.api.app import create_app
from voxpilot.config import Settings
from voxpilot.db.session import Store
from voxpilot.desk import Desk


def prepared(path):
    Desk(path)
    store = Store(path)
    store.init()
    store.close()
    return create_app(Settings(profile="persistent"), db_path=path)


def login(c, alias="customer-a", code="demo-a-2468"):
    return c.post("/v1/demo/login", json={"alias": alias, "access_code": code})


def test_verified_customer_scope_consent_and_forget(tmp_path):
    app = prepared(tmp_path / "persistent.sqlite")
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        assert c.post("/v1/calls", json={}).status_code == 401
        assert login(c, code="bad").status_code == 401
        login(c).raise_for_status()
        call = new(c).json()["call_id"]
        turn(c, call, "one", 0, "Friday 10 AM")
        turn(c, call, "two", 1, "yes")
        assert (
            c.put("/v1/me/preferences", json={"language": "ta", "consent": False}).status_code
            == 422
        )
        assert (
            c.put("/v1/me/preferences", json={"language": "ta", "consent": True}).json()["language"]
            == "ta"
        )
        assert c.delete("/v1/me/preferences").status_code == 204
        assert c.get("/v1/me/preferences").json()["preference"] is None
        assert c.get(f"/v1/calls/{call}").json()["booking"] == "fri10"
        login(c, "customer-b", "demo-b-8642").raise_for_status()
        assert c.get(f"/v1/calls/{call}").status_code == 404
        other = new(c).json()["call_id"]
        assert other != call
        assert turn(c, other, "x", 0, "Friday 10 AM").json()["code"] == "TAKEN"
