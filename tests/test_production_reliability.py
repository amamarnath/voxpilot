"""Production reliability: bounded failures and independent call progress."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.test_api import ORIGIN
from voxpilot.agent.contracts import Intent
from voxpilot.agent.providers import Groq, ProviderUnavailable
from voxpilot.agent.resilience import ProviderBusy, ProviderGate
from voxpilot.api.app import create_app
from voxpilot.desk import Desk


def test_provider_circuit_blocks_retries_then_probes():
    now = [0]
    replies = [503, 503, 503, 200]
    requests = []

    def handler(_req):
        requests.append(True)
        code = replies.pop(0)
        return httpx.Response(
            code,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"intent":"info","language":"en","slot":null,"needs_clarification":false}'
                            )
                        }
                    }
                ]
            },
        )

    provider = Groq("mock", "mock-model", httpx.MockTransport(handler))
    provider.gate = ProviderGate(clock=lambda: now[0])
    for _ in range(3):
        with pytest.raises(ProviderUnavailable):
            provider.interpret("unknown")
    assert provider.gate.status()["circuit"] == "open"
    with pytest.raises(ProviderUnavailable):
        provider.interpret("unknown")
    assert len(requests) == 3
    now[0] = 31
    assert provider.gate.status()["circuit"] == "half_open"
    assert provider.interpret("request").intent == "info"
    assert provider.gate.status()["circuit"] == "closed"
    assert len(requests) == 4


def test_provider_bulkhead_limits_concurrent_requests():
    gate = ProviderGate(capacity=1)
    entered, release = Event(), Event()

    def operation():
        entered.set()
        assert release.wait(5)
        return "ok"

    with ThreadPoolExecutor(max_workers=2) as executor:
        task = executor.submit(gate.run, operation)
        try:
            assert entered.wait(3)
            with pytest.raises(ProviderBusy):
                gate.run(lambda: "should not execute")
            assert gate.status()["rejected_requests"] == 1
        finally:
            release.set()
        assert task.result(timeout=5) == "ok"


def test_slow_intent_does_not_delay_unrelated_known_call(tmp_path):
    pytest.importorskip("langgraph")
    from voxpilot.agent.graph import Agent

    desk = Desk(tmp_path / "desk.sqlite")
    entered, release = Event(), Event()

    class Slow:
        def interpret(self, text):
            entered.set()
            assert release.wait(5)
            return Intent(intent="info", language="en", slot=None, needs_clarification=False)

    agent = Agent(desk, Slow())
    a = desk.create()["call_id"]
    b = next(
        c for c in (desk.create()["call_id"] for _ in range(64)) if hash(c) % 64 != hash(a) % 64
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        slow = executor.submit(agent.turn, a, "slow", 0, "could you tell me more about everything")
        try:
            assert entered.wait(3)
            fast = executor.submit(agent.turn, b, "fast", 0, "Friday 10 AM")
            assert fast.result(timeout=2)["pending"] == "fri10"
        finally:
            release.set()
        assert slow.result(timeout=5)["booking"] is None


def test_readiness_distinguishes_database_failure_from_liveness(monkeypatch):
    app = create_app()
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/ready").json() == {"status": "ready"}

        @contextmanager
        def failed():
            raise sqlite3.OperationalError("synthetic failure")
            yield

        monkeypatch.setattr(app.state.turns.desk, "_read", failed)
        assert client.get("/health").status_code == 200
        error = client.get("/ready")
        assert error.status_code == 503
        assert error.json()["error"]["code"] == "NOT_READY"
        assert "synthetic failure" not in error.text
        assert error.headers["x-frame-options"] == "DENY"


def test_provider_secret_file_is_private_and_rejects_invalid(tmp_path):
    from pydantic import SecretStr, ValidationError

    from voxpilot.config import Settings

    secret = tmp_path / "key"
    secret.write_text("fictional-secret\n")
    cfg = Settings(_env_file=None, sarvam_key_file=secret, allow_external_audio=True, stt="sarvam")
    assert cfg.sarvam_key.get_secret_value() == "fictional-secret"
    assert "fictional-secret" not in repr(cfg)
    with pytest.raises(ValidationError, match="Choose either"):
        Settings(_env_file=None, sarvam_key_file=secret, sarvam_key=SecretStr("mock"))
    secret.write_text("  ")
    with pytest.raises(ValidationError, match="secret file is invalid"):
        Settings(_env_file=None, sarvam_key_file=secret)


def test_database_secret_file_builds_escaped_private_driver_url(tmp_path):
    from sqlalchemy.engine import make_url

    from voxpilot.config import Settings

    secret = tmp_path / "db-key"
    secret.write_text("fictional@:/password\n")
    cfg = Settings(_env_file=None, profile="deployment", database_password_file=secret)
    url = make_url(cfg.database_url.get_secret_value())
    assert url.password == "fictional@:/password"
    assert url.drivername == "postgresql+psycopg"
    assert "fictional" not in repr(cfg)


def test_open_audio_socket_rejects_revoked_session(tmp_path):
    from starlette.websockets import WebSocketDisconnect

    from tests.test_api import new
    from tests.test_customers import login, prepared
    from tests.test_socket import HELLO, socket

    app = prepared(tmp_path / "socket-revocation.sqlite")
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        login(client).raise_for_status()
        call = new(client).json()["call_id"]
        with socket(client, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            assert ws.receive_json()["type"] == "hello"
            client.post("/v1/customer/logout", json={}).raise_for_status()
            ws.send_json({"type": "reply.read"})
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 4401
