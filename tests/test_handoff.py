from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new, turn
from tests.test_customers import login, prepared


def test_staff_queue_claim_and_no_late_write(tmp_path):
    with TestClient(
        prepared(tmp_path / "persistent.sqlite"), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as c:
        login(c).raise_for_status()
        call = new(c).json()["call_id"]
        turn(c, call, "p", 0, "Friday 10 AM")
        body = {"event_id": "staff", "version": 1, "reason": "explicit"}
        ticket = c.post(f"/v1/calls/{call}/handoff", json=body).raise_for_status().json()
        assert ticket["state"] == "queued"
        assert c.post(f"/v1/calls/{call}/handoff", json=body).json() == ticket
        assert c.get("/v1/tickets").status_code == 401
        c.post(
            "/v1/operator/login", json={"alias": "operator-a", "access_code": "demo-ops-1357"}
        ).raise_for_status()
        t = (
            c.post(f"/v1/tickets/{ticket['id']}/claim", json={"version": 0})
            .raise_for_status()
            .json()
        )
        assert t["state"] == "claimed"
        assert turn(c, call, "old", 1, "yes").status_code == 409
        assert turn(c, call, "next", 2, "yes").json()["booking"] is None
        c.post(
            "/v1/operator/login", json={"alias": "operator-b", "access_code": "demo-ops-9753"}
        ).raise_for_status()
        assert c.post(f"/v1/tickets/{ticket['id']}/release", json={"version": 1}).status_code == 409
