"""Deployment smoke: isolated, disposable real PostgreSQL and real migrations."""

import os
import secrets
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from voxpilot.api.app import create_app
from voxpilot.config import Settings
from voxpilot.db.credentials import provision
from voxpilot.db.session import Store

ORIGIN = "http://127.0.0.1:8012"


@pytest.mark.skipif(
    not os.environ.get("VOXPILOT_PG_DEPLOY_TEST_URL"),
    reason="dedicated PostgreSQL deployment runtime unavailable",
)
def test_postgres_deployment_migration_identity_restart(monkeypatch):
    url = os.environ["VOXPILOT_PG_DEPLOY_TEST_URL"]
    monkeypatch.setenv("VOXPILOT_PROFILE", "deployment")
    monkeypatch.setenv("VOXPILOT_DATABASE_URL", url)
    monkeypatch.setenv("VOXPILOT_SCHEDULE_MODE", "service")
    monkeypatch.setenv("VOXPILOT_AUTH_MODE", "managed")
    monkeypatch.setenv("VOXPILOT_PROVIDER", "rules")
    monkeypatch.setenv("VOXPILOT_STT", "off")
    monkeypatch.setenv("VOXPILOT_TTS", "local_browser")
    monkeypatch.setenv("VOXPILOT_ALLOW_EXTERNAL", "false")
    monkeypatch.setenv("VOXPILOT_ALLOW_EXTERNAL_AUDIO", "false")
    command.upgrade(Config("alembic.ini"), "head")
    command.upgrade(Config("alembic.ini"), "head")
    suffix = secrets.token_hex(5)
    customer = "customer-" + suffix
    other = "other-" + suffix
    operator = "operator-" + suffix
    password = secrets.token_hex(16)
    store = Store.postgres(url)
    try:
        for alias, role in [(customer, "customer"), (other, "customer"), (operator, "operator")]:
            provision(store, alias, password, role)
    finally:
        store.close()

    def login(client, alias, role="demo"):
        client.post(
            f"/v1/{role}/login", json={"alias": alias, "access_code": password}
        ).raise_for_status()

    with TestClient(
        create_app(Settings(allowed_origin=ORIGIN)), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as client:
        assert client.get("/health").status_code == 200
        assert client.post("/v1/calls", json={}).status_code == 401
        login(client, customer)
        call = client.post("/v1/calls", json={}).raise_for_status().json()["call_id"]
        day = next(
            d
            for d in (create_app_date(client) + timedelta(days=i) for i in range(1, 7))
            if d.weekday() != 6
        )
        path = f"/v1/calls/{call}"
        slots = client.get(
            path + "/availability", params={"day": day.isoformat(), "service": "standard"}
        ).raise_for_status().json()["slots"]
        slot = slots[0]["slot"]
        proposal = client.post(
            path + "/turns", json={"event_id": "p", "version": 0, "text": "book " + slot}
        ).raise_for_status().json()
        assert proposal["pending"] == slot and proposal["booking"] is None
        confirm = {"event_id": "c", "version": 1, "text": "yes"}
        receipt = client.post(path + "/turns", json=confirm).raise_for_status().json()
        assert receipt["booking"] == slot
        assert client.post(path + "/turns", json=confirm).json() == receipt
        client.put(
            "/v1/me/preferences", json={"language": "ta", "consent": True}
        ).raise_for_status()
        token_cookies = dict(client.cookies)
    with TestClient(
        create_app(Settings(allowed_origin=ORIGIN)), base_url=ORIGIN, headers={"Origin": ORIGIN},
        cookies=token_cookies,
    ) as client:
        assert client.get(path).json() == receipt
        assert client.get("/v1/me/preferences").json()["preference"]["language"] == "ta"
        login(client, other)
        assert client.get(path).status_code == 404
        login(client, customer)
        ticket = client.post(
            path + "/handoff", json={"event_id": "staff", "version": 2, "reason": "explicit"}
        ).raise_for_status().json()
        assert ticket["state"] == "queued"
        login(client, operator, "operator")
        claim = client.post(
            f"/v1/tickets/{ticket['id']}/claim", json={"version": 0}
        ).raise_for_status().json()
        assert claim["state"] == "claimed"
        client.post("/v1/operator/logout", json={}).raise_for_status()
        assert client.get("/v1/tickets").status_code == 401


def create_app_date(client):
    return client.app.state.turns.desk._now().date()
