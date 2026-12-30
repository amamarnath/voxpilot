from datetime import date

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from .schemas import CallId, CallState, CreateCall, TurnRequest
from .session import COOKIE

router = APIRouter(prefix="/v1/calls")


def _rate_limit(request: Request, bucket: str, *, by_client: bool = False):
    limiter = getattr(request.app.state, "limiter", None)
    if limiter is None:
        return None
    client_key = request.client.host if request.client else "local"
    identity = client_key if by_client else (request.cookies.get(COOKIE) or client_key)
    allowed, retry_after = limiter.allow(f"{bucket}:{identity}")
    if not allowed:
        metrics = getattr(request.app.state, "metrics", None)
        if metrics is not None:
            metrics.inc_rate_limited()
        return JSONResponse(
            {"error": {"code": "RATE_LIMITED", "message": "Too many requests; slow down briefly."}},
            status_code=429,
            headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
        )
    return None


@router.post("", status_code=201, response_model=CallState)
def create_call(body: CreateCall, request: Request, response: Response):
    limited = _rate_limit(request, "create", by_client=True)
    if limited is not None:
        return limited
    app = request.app.state
    token, result = app.sessions.open_call(
        request.cookies.get(COOKIE), body.preferred_language, app.turns.create
    )
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=app.settings.allowed_origin.startswith("https://"),
        path="/",
    )
    return result


@router.get("/{call_id}", response_model=CallState)
def get_call(call_id: CallId, request: Request):
    app = request.app.state
    language = app.sessions.ownership(request.cookies.get(COOKIE), call_id)
    return app.turns.state(call_id, language)


@router.post("/{call_id}/turns", response_model=CallState)
def send_turn(call_id: CallId, turn: TurnRequest, request: Request):
    limited = _rate_limit(request, f"turn:{call_id}")
    if limited is not None:
        return limited
    app = request.app.state
    app.sessions.ownership(request.cookies.get(COOKIE), call_id)
    result = app.turns.send(call_id, turn)
    bus = getattr(app, "events", None)
    if bus is not None:
        bus.publish(
            "call.turn",
            call_id=call_id[:8],
            version=result["version"],
            code=result["code"],
            language=result["language"],
            has_pending=result["pending"] is not None,
            has_booking=result["booking"] is not None,
        )
    if result["code"] == "HANDOFF" and getattr(app, "repo", None):
        from voxpilot.services.handoff import enqueue

        who = app.repo.identity(request.cookies.get(COOKIE), "customer")
        enqueue(app.repo, app.turns.desk, who, call_id, "explicit")
        if bus is not None:
            bus.publish("handoff.enqueued", call_id=call_id[:8], reason="explicit")
    return result


@router.get("/{call_id}/availability")
def availability(call_id: CallId, request: Request, day: date, service: str = "standard"):
    app = request.app.state
    app.sessions.ownership(request.cookies.get(COOKIE), call_id)
    desk = app.turns.desk
    if not hasattr(desk, "day_availability"):
        raise HTTPException(404, "Enable service calendar profile.")
    if service not in desk.center.services:
        raise HTTPException(422, "Unknown service")
    return {
        "date": day.isoformat(),
        "service": service,
        "timezone": desk.center.timezone,
        "center": desk.center.name,
        "slots": desk.day_availability(call_id, day, service),
        "services": {
            k: {"name": v.name, "minutes": v.minutes} for k, v in desk.center.services.items()
        },
    }
