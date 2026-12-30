import asyncio
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from voxpilot.db.repositories import StoreError
from voxpilot.operations.events import format_sse
from voxpilot.services import preferences
from voxpilot.services.handoff import enqueue

from .schemas import EventId, Language, Version
from .session import COOKIE

router = APIRouter()
OPERATOR_COOKIE = "voxpilot_operator"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LoginBody(Strict):
    alias: str = Field(min_length=1, max_length=32)
    access_code: str = Field(min_length=1, max_length=64)


class PrefBody(Strict):
    language: Language
    consent: Literal[True]


class HandoffBody(Strict):
    event_id: EventId
    version: Version
    reason: Literal["explicit", "uncertainty"] = "explicit"


class ClaimBody(Strict):
    version: Version


def repo(request):
    value = getattr(request.app.state, "repo", None)
    if value is None:
        raise StoreError(403, "LOCAL_TEMP", "Start persistent synthetic profile first.")
    return value


def customer(request):
    return repo(request).identity(request.cookies.get(COOKIE), "customer")


def operator(request):
    return repo(request).identity(request.cookies.get(OPERATOR_COOKIE), "operator")


def set_cookie(response, request, name, token):
    response.set_cookie(
        name,
        token,
        httponly=True,
        samesite="strict",
        secure=request.app.state.settings.allowed_origin.startswith("https://"),
        path="/",
    )


@router.post("/v1/demo/login")
def login(body: LoginBody, request: Request, response: Response):
    token = repo(request).login(body.alias, body.access_code, "customer")
    set_cookie(response, request, COOKIE, token)
    return {"identity": body.alias, "mode": repo(request).auth_mode}


@router.post("/v1/operator/login")
def login_operator(body: LoginBody, request: Request, response: Response):
    token = repo(request).login(body.alias, body.access_code, "operator")
    set_cookie(response, request, OPERATOR_COOKIE, token)
    return {"identity": body.alias, "mode": repo(request).auth_mode}


@router.get("/v1/me/preferences")
def get_pref(request: Request):
    return {"preference": repo(request).preference(customer(request))}


@router.put("/v1/me/preferences")
def put_pref(body: PrefBody, request: Request):
    return preferences.remember(repo(request), customer(request), body.language, body.consent)


@router.delete("/v1/me/preferences", status_code=204)
def delete_pref(request: Request):
    preferences.forget(repo(request), customer(request))
    return Response(status_code=204)


@router.post("/v1/calls/{call_id}/handoff", status_code=201)
def handoff(call_id: str, body: HandoffBody, request: Request):
    r = repo(request)
    who = customer(request)
    r.owner(who, call_id)
    desk = request.app.state.turns.desk
    desk.send(call_id, body.event_id, body.version, "staff")
    return enqueue(r, desk, who, call_id, body.reason)


@router.get("/v1/tickets")
def tickets(request: Request):
    operator(request)
    return {"items": repo(request).tickets()}


@router.post("/v1/tickets/{ticket_id}/claim")
def claim(ticket_id: str, body: ClaimBody, request: Request):
    return repo(request).transition(ticket_id, operator(request), body.version, "claim")


@router.post("/v1/tickets/{ticket_id}/release")
def release(ticket_id: str, body: ClaimBody, request: Request):
    return repo(request).transition(ticket_id, operator(request), body.version, "release")


@router.get("/v1/operator/calls")
def operator_calls(request: Request):
    operator(request)
    desk = request.app.state.turns.desk
    keep = ("call_id", "version", "code", "language", "pending", "booking", "paused")
    return {
        "items": [
            {"customer": owner["customer"], **{k: state[k] for k in keep}}
            for owner in repo(request).call_owners()
            for state in [desk.state(owner["call_id"])]
        ]
    }


@router.get("/v1/operator/calls/{call_id}")
def operator_call(call_id: str, request: Request):
    operator(request)
    if not any(x["call_id"] == call_id for x in repo(request).call_owners()):
        raise StoreError(404, "CALL_NOT_FOUND", "Synthetic call not found.")
    desk = request.app.state.turns.desk
    return {"call_id": call_id, "timeline": desk.history(call_id)}


@router.get("/v1/metrics")
def metrics(request: Request):
    operator(request)
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "reports" / "metrics.json"
    if not path.is_file():
        return {
            "mode": "no_runs",
            "cases": 0,
            "completed": 0,
            "languages": {},
            "asr": None,
            "latency": None,
            "live_llm": False,
        }
    result = json.loads(path.read_text(encoding="utf-8"))
    checks = {}
    for name, filename in (
        ("public_fleurs", "fleurs_smoke.json"),
        ("synthetic_espeak", "asr_smoke_local.json"),
        ("cloud_fleurs", "fleurs_smoke_cloud.json"),
        ("cloud_espeak", "asr_smoke_cloud.json"),
    ):
        evidence = path.parent / filename
        if evidence.is_file():
            report = json.loads(evidence.read_text(encoding="utf-8"))
            if isinstance(report.get("languages"), dict):
                checks[name] = report["languages"]
    sarvam = path.parent / "sarvam_smoke.json"
    if sarvam.is_file():
        evidence = json.loads(sarvam.read_text(encoding="utf-8"))
        for group in ("public", "synthetic"):
            if isinstance(evidence.get(group), dict):
                checks[f"sarvam_{group}"] = evidence[group]
        result["sarvam_tts"] = evidence.get("streamed_tts", [])
    if checks:
        result["speech_checks"] = checks
    live = path.parent / "live_llm_smoke.json"
    if live.is_file():
        evidence = json.loads(live.read_text(encoding="utf-8"))
        result["live_llm_checks"] = {
            k: evidence[k]
            for k in (
                "model",
                "cases",
                "passed",
                "requests",
                "successful_responses",
                "request_elapsed_ms",
                "results",
            )
            if k in evidence
        }
    calendar = path.parent / "calendar_eval.json"
    if calendar.is_file():
        evidence = json.loads(calendar.read_text(encoding="utf-8"))
        result["calendar_checks"] = {
            k: evidence[k]
            for k in ("cases", "passed", "unauthorized_mutations", "languages", "families")
        }
        before = path.parent / "calendar_eval_before_fix.json"
        if before.is_file():
            baseline = json.loads(before.read_text(encoding="utf-8"))
            result["calendar_checks"]["baseline_passed"] = baseline["passed"]
    voice_e2e = path.parent / "voice_e2e.json"
    if voice_e2e.is_file():
        evidence = json.loads(voice_e2e.read_text(encoding="utf-8"))
        result["voice_e2e"] = {
            "passed": bool(evidence.get("passed")),
            "stages": len(evidence.get("stages", [])),
        }
    for filename, key in (
        ("postgres_smoke.json", "postgres_checks"),
        ("voice_interrupt_smoke.json", "interrupt_check"),
        ("calendar_load.json", "calendar_load"),
        ("production_reliability.json", "production_reliability"),
    ):
        report_path = path.parent / filename
        if report_path.is_file():
            result[key] = json.loads(report_path.read_text(encoding="utf-8"))
    provider = getattr(request.app.state.turns.agent, "provider", None)
    gate = getattr(provider, "gate", None)
    if gate is not None:
        result["provider_resilience"] = gate.status()
    result["operational_counts"] = request.app.state.telemetry.outcome_counts()
    result["runtime_latency"] = request.app.state.telemetry.latency_summary()
    if hasattr(request.app.state, "metrics"):
        result["observability"] = {
            **request.app.state.metrics.snapshot(),
            "recent_spans": len(request.app.state.tracer.recent(256))
            if hasattr(request.app.state, "tracer")
            else 0,
            "prometheus_endpoint": "/metrics",
            "events_endpoint": "/v1/operator/events",
        }
    return result


@router.get("/v1/operator/traces")
def operator_traces(request: Request, limit: int = 50):
    operator(request)
    tracer = getattr(request.app.state, "tracer", None)
    return {"items": tracer.recent(limit) if tracer is not None else []}


@router.get("/v1/operator/events")
async def operator_events(request: Request):
    operator(request)
    bus = getattr(request.app.state, "events", None)
    if bus is None:
        raise StoreError(503, "EVENTS_UNAVAILABLE", "Live event stream unavailable.")
    sub = bus.subscribe()
    if sub is None:
        raise StoreError(429, "TOO_MANY_SUBSCRIBERS", "Operator stream capacity reached.")
    _loop, queue = sub

    async def generate():
        try:
            yield format_sse({"id": 0, "type": "system.heartbeat", "status": "connected"})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield format_sse(payload)
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            bus.unsubscribe(sub)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/v1/customer/logout")
def customer_logout(request: Request, response: Response):
    repo(request).logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/v1/operator/logout")
def operator_logout(request: Request, response: Response):
    repo(request).logout(request.cookies.get(OPERATOR_COOKIE))
    response.delete_cookie(OPERATOR_COOKIE, path="/")
    return {"ok": True}
