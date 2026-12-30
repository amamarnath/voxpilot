"""HTTP-only container smoke against the fictional, loopback VoxPilot demo."""

import argparse
import json
import os
from datetime import date, timedelta
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener


def run(origin, managed=False, verify_persisted=False):
    customer = build_opener(HTTPCookieProcessor(CookieJar()))
    operator = build_opener(HTTPCookieProcessor(CookieJar()))

    def req(path, data=None, client=customer, expect=200):
        payload = None if data is None else json.dumps(data).encode()
        headers = {"Origin": origin}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        try:
            with client.open(
                Request(origin + path, data=payload, headers=headers), timeout=15
            ) as r:
                assert r.status == expect, (path, r.status)
                return r.read()
        except HTTPError as exc:
            if exc.code != expect:
                raise
            return exc.read()

    def get(path, data=None, client=customer, expect=200):
        return json.loads(req(path, data, client, expect))

    assert get("/health")["status"] == "ok"
    assert get("/ready")["status"] == "ready"
    assert b"<html" in req("/").lower() or b"<!doctype html" in req("/").lower()
    assert req("/audio-demo")
    get("/v1/calls", {}, expect=401)
    if managed:
        get("/v1/demo/login", {"alias": "customer-a", "access_code": "demo-a-2468"}, expect=401)
    customer_login = (
        {"alias": "smoke-customer", "access_code": os.environ["VP_SMOKE_CUSTOMER_PASSWORD"]}
        if managed
        else {"alias": "customer-a", "access_code": "demo-a-2468"}
    )
    get("/v1/demo/login", customer_login)
    initial = get("/v1/calls", {}, expect=201)
    if verify_persisted:
        assert initial["booking"] is not None
        return {"database_restart_recovery": True, "passed": True}
    call = initial["call_id"]
    path = f"/v1/calls/{call}"
    day = next(
        d for d in (date.today() + timedelta(days=i) for i in range(1, 7)) if d.weekday() != 6
    )
    slots = get(path + "/availability?day=" + day.isoformat() + "&service=standard")["slots"]
    slot = slots[0]["slot"]
    proposal = get(path + "/turns", {"event_id": "p", "version": 0, "text": "book " + slot})
    assert proposal["pending"] == slot and proposal["booking"] is None
    confirmation = {"event_id": "c", "version": 1, "text": "yes"}
    receipt = get(path + "/turns", confirmation)
    assert receipt["booking"] == slot
    assert get(path + "/turns", confirmation) == receipt
    operator_login = (
        {"alias": "smoke-operator", "access_code": os.environ["VP_SMOKE_OPERATOR_PASSWORD"]}
        if managed
        else {"alias": "operator-a", "access_code": "demo-ops-1357"}
    )
    get("/v1/operator/login", operator_login, operator)
    metrics = get("/v1/metrics", client=operator)
    assert metrics["postgres_checks"]["full_suite_passed"] >= 108
    assert metrics["interrupt_check"]["passed"]
    return {
        "mode": "actual_docker_compose_loopback_http",
        "health": True,
        "managed_authentication": managed,
        "database_readiness": True,
        "console": True,
        "audio_page": True,
        "unauthenticated_blocked": True,
        "calendar_proposal": True,
        "booking_confirmed": True,
        "idempotent_replay": True,
        "operator_metrics": True,
        "passed": True,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--origin", default="http://127.0.0.1:5179")
    p.add_argument("--managed", action="store_true")
    p.add_argument("--verify-persisted", action="store_true")
    args = p.parse_args()
    print(json.dumps(run(args.origin, args.managed, args.verify_persisted), indent=2))
