import pytest
from fastapi.testclient import TestClient

from tests.test_api import ORIGIN
from voxpilot.api.app import create_app
from voxpilot.config import Settings
from voxpilot.db.credentials import provision, revoke
from voxpilot.db.models import Credential
from voxpilot.db.repositories import Repository, StoreError
from voxpilot.db.session import Store


def test_managed_password_and_session_revoke(tmp_path):
    store = Store(tmp_path / "auth.sqlite")
    store.init()
    try:
        provision(store, "owner-one", "demo-strong-passphrase", "operator")
        repository = Repository(store, auth_mode="managed")
        with store.session() as db:
            credential = db.get(Credential, "owner-one")
            assert (
                "demo-strong-passphrase" not in credential.password_hash
                and len(credential.salt) == 32
            )
        with pytest.raises(StoreError):
            repository.login("operator-a", "demo-ops-1357", "operator")
        with pytest.raises(StoreError):
            repository.login("owner-one", "demo-strong-passphrase", "customer")
        token = repository.login("owner-one", "demo-strong-passphrase", "operator")
        assert repository.identity(token, "operator") == "owner-one"
        repository.logout(token)
        with pytest.raises(StoreError):
            repository.identity(token, "operator")
        token2 = repository.login("owner-one", "demo-strong-passphrase", "operator")
        revoke(store, "owner-one")
        with pytest.raises(StoreError):
            repository.identity(token2, "operator")
    finally:
        store.close()


def test_throttle_and_window(tmp_path):
    tick = [0]
    store = Store(tmp_path / "auth.sqlite")
    store.init()
    try:
        provision(store, "owner-one", "demo-strong-passphrase", "operator")
        repository = Repository(store, clock=lambda: tick[0], auth_mode="managed")
        for _ in range(5):
            with pytest.raises(StoreError) as e:
                repository.login("owner-one", "bad", "operator")
            assert e.value.status == 401
        with pytest.raises(StoreError) as e:
            repository.login("owner-one", "demo-strong-passphrase", "operator")
        assert e.value.status == 429
        tick[0] = 901
        assert repository.login("owner-one", "demo-strong-passphrase", "operator")
    finally:
        store.close()


def test_managed_http_logout(tmp_path):
    path = tmp_path / "managed.sqlite"
    store = Store(path)
    store.init()
    provision(store, "owner-one", "demo-strong-passphrase", "operator")
    store.close()
    app = create_app(Settings(profile="persistent", auth_mode="managed"), db_path=path)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        assert (
            c.post(
                "/v1/operator/login", json={"alias": "operator-a", "access_code": "demo-ops-1357"}
            ).status_code
            == 401
        )
        assert (
            c.post(
                "/v1/operator/login",
                json={"alias": "owner-one", "access_code": "demo-strong-passphrase"},
            ).status_code
            == 200
        )
        assert c.get("/v1/tickets").status_code == 200
        assert c.post("/v1/operator/logout", json={}).status_code == 200
        assert c.get("/v1/tickets").status_code == 401
