"""M1 loopback REST API. M0 remains independently runnable."""

import secrets
import sqlite3
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError

from voxpilot.audio.recognition import WorkerClient
from voxpilot.audio.session import Streams
from voxpilot.config import Settings
from voxpilot.db.repositories import Repository, StoreError
from voxpilot.db.session import Store
from voxpilot.desk import Conflict, Desk, UnknownCall
from voxpilot.dual_mode import DualModeStore
from voxpilot.operations.events import EventBus
from voxpilot.operations.metrics import MetricsRegistry
from voxpilot.operations.ratelimit import TokenBucketLimiter
from voxpilot.operations.telemetry import Telemetry
from voxpilot.operations.tracing import Tracer, format_traceparent, parse_traceparent
from voxpilot.services.identity import PersistentSessions
from voxpilot.services.turns import Turns

from .audio import router as audio_router
from .calls import router
from .dual import router as dual_router
from .operator import router as operator_router
from .schemas import Health
from .session import SessionError, Sessions


def error(status, code, message):
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


class Boundary:
    """Gate host, origin and actual streamed JSON size without logging inputs."""

    def __init__(self, app, settings, telemetry, metrics=None, tracer=None):
        self.app, self.settings, self.telemetry = app, settings, telemetry
        self.metrics, self.tracer = metrics, tracer

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        headers = {k.lower(): v for k, v in scope["headers"]}
        trace_id, parent_span_id = parse_traceparent(
            headers.get(b"traceparent", b"").decode("latin-1") or None
        )
        span_id = secrets.token_hex(8)
        scope.setdefault("state", {})
        scope["state"]["trace_id"] = trace_id
        scope["state"]["span_id"] = span_id
        origin = headers.get(b"origin")
        host = headers.get(b"host", b"").decode("latin-1")
        mutating = scope["method"] not in ("GET", "HEAD", "OPTIONS")
        if host != self.settings.host or (
            (mutating or origin is not None) and origin != self.settings.allowed_origin.encode()
        ):
            return await error(403, "BAD_ORIGIN", "Use the printed local origin.")(
                scope, receive, send
            )
        if mutating and scope["method"] in ("POST", "PUT", "PATCH"):
            if (
                headers.get(b"content-type", b"").split(b";")[0].strip().lower()
                != b"application/json"
            ):
                return await error(415, "JSON_REQUIRED", "Send application/json.")(
                    scope, receive, send
                )
            body = bytearray()
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                body.extend(event.get("body", b""))
                if len(body) > self.settings.max_json_bytes:
                    return await error(413, "BODY_TOO_LARGE", "Request too large.")(
                        scope, receive, send
                    )
                if not event.get("more_body", False):
                    break
            original = receive
            used = False

            async def buffered():
                nonlocal used
                if not used:
                    used = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await original()

            receive = buffered

        async def protected_send(event):
            if event["type"] == "http.response.start":
                status = event["status"]
                outcome = (
                    "ok"
                    if status < 400
                    else (
                        "conflict"
                        if status == 409
                        else ("unavailable" if status >= 500 else "invalid")
                    )
                )
                elapsed_ms = (time.perf_counter() - start) * 1000
                self.telemetry.record(
                    trace_id=trace_id,
                    stage="http",
                    outcome=outcome,
                    elapsed_ms=elapsed_ms,
                )
                if self.metrics is not None:
                    self.metrics.observe_stage("http", outcome, elapsed_ms)
                if self.tracer is not None and scope.get("path") not in ("/metrics", "/health"):
                    self.tracer.record(
                        trace_id=trace_id,
                        span_id=span_id,
                        parent_span_id=parent_span_id,
                        name=f"{scope.get('method', 'HTTP')} {scope.get('path', '/')}",
                        elapsed_ms=elapsed_ms,
                        status="error" if status >= 500 else "ok",
                        attributes={
                            "stage": "http",
                            "outcome": outcome,
                            "status_code": status,
                            "method": scope.get("method", "GET"),
                        },
                    )
                event["headers"] = list(event.get("headers", [])) + [
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                    (b"permissions-policy", b"camera=(), geolocation=(), microphone=(self)"),
                    (b"traceparent", format_traceparent(trace_id, span_id).encode("ascii")),
                    (b"x-trace-id", trace_id.encode("ascii")),
                ]
            await send(event)

        return await self.app(scope, receive, protected_send)


def create_app(settings=None, *, db_path=None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        with tempfile.TemporaryDirectory(prefix="voxpilot-m1-") as folder:
            path = (
                Path(db_path)
                if db_path
                else (
                    settings.persistent_db
                    if settings.profile == "persistent"
                    else Path(folder) / "desk.sqlite"
                )
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            app.state.repo = None
            persistent_store = None
            if settings.profile == "deployment":
                from voxpilot.db.postgres import PostgresDesk

                if settings.schedule_mode == "service":
                    from voxpilot.calendar import config
                    from voxpilot.db.postgres_calendar import PostgresCalendarDesk

                    desk = PostgresCalendarDesk(
                        settings.database_url.get_secret_value(),
                        center=config(settings.service_config),
                    )
                else:
                    desk = PostgresDesk(settings.database_url.get_secret_value())
            elif settings.schedule_mode == "service":
                from voxpilot.calendar import config
                from voxpilot.calendar_desk import CalendarDesk

                desk = CalendarDesk(path, center=config(settings.service_config))
            else:
                desk = Desk(path)
            checkpoint_db = None
            try:
                from voxpilot.agent.graph import Agent
                from voxpilot.agent.providers import Groq, Rules

                try:
                    from langgraph.checkpoint.sqlite import SqliteSaver

                    checkpoint_db = sqlite3.connect(
                        Path(folder) / "agent.sqlite", check_same_thread=False
                    )
                    checkpointer = SqliteSaver(checkpoint_db)
                except ImportError:
                    checkpointer = None
                provider = (
                    Groq(settings.llm_key.get_secret_value(), settings.llm_model)
                    if settings.provider == "groq"
                    else Rules()
                )
                agent = Agent(desk, provider, checkpointer)
                app.state.agent_mode = settings.provider
            except ImportError:
                if settings.provider == "groq":
                    raise
                from voxpilot.agent.local import DirectAgent

                agent = DirectAgent(desk)
                app.state.agent_mode = "controlled_rules_no_graph"
            app.state.turns = Turns(desk, agent)
            if settings.profile in ("persistent", "deployment"):
                persistent_store = (
                    Store.postgres(settings.database_url.get_secret_value())
                    if settings.profile == "deployment"
                    else Store(path)
                )
                if not inspect(persistent_store.engine).has_table("vp_customers"):
                    persistent_store.close()
                    raise RuntimeError("Run Alembic upgrade head for persistent profile.")
                repo = Repository(persistent_store, auth_mode=settings.auth_mode)
                repo.seed()
                app.state.repo = repo
                app.state.sessions = PersistentSessions(repo, desk, app.state.turns)
            else:
                app.state.sessions = Sessions(settings.max_sessions, settings.max_calls_per_session)
            app.state.streams = Streams()
            app.state.streaming_tts = None
            app.state.fallback_recognizer = None
            if settings.tts == "sarvam":
                from voxpilot.audio.sarvam import SarvamTTS

                app.state.streaming_tts = SarvamTTS(settings.sarvam_key.get_secret_value())
            if settings.stt == "sarvam":
                from voxpilot.audio.sarvam import SarvamSpeech

                app.state.recognizer = SarvamSpeech(settings.sarvam_key.get_secret_value())
                app.state.fallback_recognizer = WorkerClient()
            elif settings.stt == "groq":
                from voxpilot.audio.cloud_recognition import GroqSpeech

                app.state.recognizer = GroqSpeech(
                    settings.llm_key.get_secret_value(), settings.speech_model
                )
            else:
                app.state.recognizer = WorkerClient() if settings.stt == "local" else None
            try:
                yield
            finally:
                if app.state.recognizer:
                    await app.state.recognizer.close()
                if app.state.fallback_recognizer:
                    await app.state.fallback_recognizer.close()
                if checkpoint_db:
                    checkpoint_db.close()
                if persistent_store:
                    persistent_store.close()
                if settings.profile == "deployment":
                    desk.close()

    app = FastAPI(title="VoxPilot", version="0.3.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.telemetry = Telemetry()
    app.state.metrics = MetricsRegistry()
    app.state.tracer = Tracer()
    app.state.limiter = TokenBucketLimiter(capacity=60.0, refill_per_sec=10.0)
    app.state.events = EventBus()
    app.state.dual = DualModeStore()
    app.add_middleware(
        Boundary,
        settings=settings,
        telemetry=app.state.telemetry,
        metrics=app.state.metrics,
        tracer=app.state.tracer,
    )
    app.include_router(router)
    app.include_router(audio_router)
    app.include_router(dual_router)
    app.include_router(operator_router)

    assets = Path(__file__).resolve().parents[1] / "web"

    @app.get("/audio-demo", include_in_schema=False)
    def audio_page():
        return FileResponse(assets / "audio.html")

    @app.get("/dual", include_in_schema=False)
    def dual_page():
        return FileResponse(assets / "dual.html")

    @app.get("/audio-demo/{name}", include_in_schema=False)
    def audio_asset(name: str):
        if name not in {
            "capture.mjs",
            "input-worklet.js",
            "audio-demo.mjs",
            "player.mjs",
            "output-worklet.js",
            "replay.mjs",
            "dual.mjs",
        }:
            raise HTTPException(404)
        return FileResponse(assets / name, media_type="text/javascript")

    @app.get("/v1/agent/status", include_in_schema=False)
    def agent_status(request: Request):
        return {
            "mode": request.app.state.agent_mode,
            "external_inference": settings.provider == "groq",
        }

    @app.get("/v1/site-mode")
    def site_mode():
        return {
            "auth_mode": settings.auth_mode,
            "schedule_mode": settings.schedule_mode,
            "requires_account": settings.profile != "local",
            "speech_mode": settings.stt,
            "voice_mode": settings.tts,
            "external_audio": settings.stt in ("groq", "sarvam") or settings.tts == "sarvam",
        }

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics(request: Request):
        state = request.app.state
        provider = getattr(state.turns.agent, "provider", None) if hasattr(state, "turns") else None
        gate = getattr(provider, "gate", None)
        if gate is not None:
            state.metrics.set_circuit_state(gate.status()["circuit"])
        return PlainTextResponse(
            state.metrics.render_prometheus(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @app.get("/health", response_model=Health)
    def health():
        return Health()

    @app.get("/ready", include_in_schema=False)
    def readiness(request: Request):
        started = time.perf_counter()
        outcome = "ok"
        try:
            with request.app.state.turns.desk._read() as db:
                db.execute("SELECT 1").fetchone()
        except (AttributeError, SQLAlchemyError, sqlite3.Error):
            outcome = "unavailable"
        request.app.state.telemetry.record(
            trace_id=getattr(request.state, "trace_id", secrets.token_hex(16)),
            stage="database",
            outcome=outcome,
            elapsed_ms=(time.perf_counter() - started) * 1000,
        )
        if outcome != "ok":
            return error(503, "NOT_READY", "Database temporarily unavailable.")
        return {"status": "ready"}

    @app.exception_handler(StoreError)
    @app.exception_handler(SessionError)
    async def session_error(_request: Request, exc: SessionError):
        return error(exc.status, exc.code, exc.message)

    @app.exception_handler(Conflict)
    async def conflict(_request: Request, _exc):
        return error(409, "TURN_CONFLICT", "Check latest proposal or reuse the same event.")

    @app.exception_handler(UnknownCall)
    async def missing(_request: Request, _exc):
        return error(404, "CALL_NOT_FOUND", "Call not in this session.")

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValueError)
    async def malformed(_request: Request, _exc):
        return error(422, "INVALID_INPUT", "Use valid fields and short final text.")

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(sqlite3.Error)
    async def unavailable(_request: Request, _exc):
        return error(503, "STORE_UNAVAILABLE", "Retry the same turn.")

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc):
        return error(exc.status_code, "HTTP_ERROR", "Request could not be completed.")

    return app


app = create_app()
