"""Tests for Prometheus metrics, W3C distributed tracing, rate limiting, and SSE EventBus."""

import asyncio

from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new
from voxpilot.api.app import create_app
from voxpilot.config import Settings
from voxpilot.operations.events import EventBus, format_sse
from voxpilot.operations.metrics import MetricsRegistry
from voxpilot.operations.ratelimit import TokenBucketLimiter
from voxpilot.operations.tracing import Tracer, parse_traceparent


def test_prometheus_endpoint_format_and_cardinality():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        assert c.get("/health").status_code == 200
        res = c.get("/metrics")
        assert res.status_code == 200
        assert "text/plain" in res.headers["content-type"]
        body = res.text
        assert "# TYPE voxpilot_http_requests_total counter" in body
        assert "# TYPE voxpilot_active_audio_streams gauge" in body
        assert "# TYPE voxpilot_stage_duration_ms histogram" in body
        assert "voxpilot_barge_in_cancels_total" in body

    reg = MetricsRegistry()
    reg.observe_stage("unknown_stage", "ok", 10.0)
    reg.inc_audio_warning("invalid_warning")
    assert reg.snapshot()["stages_recorded"] == {}
    assert reg.snapshot()["audio_warnings"] == {}


def test_w3c_traceparent_propagation_and_redaction():
    incoming = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    tid, pid = parse_traceparent(incoming)
    assert tid == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert pid == "00f067aa0ba902b7"

    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        res = c.get("/health", headers={"traceparent": incoming})
        assert res.status_code == 200
        assert res.headers["x-trace-id"] == tid
        assert res.headers["traceparent"].startswith(f"00-{tid}-")

        # Sensitive data never appears in recorded spans.
        tracer = Tracer()
        span = tracer.record(
            trace_id=tid,
            name="asr.infer",
            elapsed_ms=123.4,
            attributes={"language": "ta", "transcript": "SECRET USER SPEECH", "token": "abc"},
        )
        assert span["attributes"] == {"language": "ta"}


def test_token_bucket_rate_limit_enforces_429_and_retry_after():
    now = [0.0]
    limiter = TokenBucketLimiter(capacity=2.0, refill_per_sec=1.0, clock=lambda: now[0])
    assert limiter.allow("k") == (True, 0)
    assert limiter.allow("k") == (True, 0)
    allowed, retry = limiter.allow("k")
    assert allowed is False and retry >= 1
    now[0] += 1.0
    assert limiter.allow("k") == (True, 0)

    app = create_app()
    app.state.limiter = TokenBucketLimiter(capacity=1.0, refill_per_sec=0.1)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        assert new(c).status_code == 201
        blocked = c.post("/v1/calls", json={})
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"
        assert app.state.metrics.snapshot()["rate_limited"] == 1


def test_event_bus_redacts_and_drops_oldest_on_slow_subscriber():
    async def run():
        bus = EventBus(max_queue=2)
        sub = bus.subscribe()
        assert sub is not None
        _loop, q = sub
        bus.publish("call.turn", call_id="abc", text="PRIVATE", pcm=b"123", version=1)
        bus.publish("audio.barge_in", call_id="abc", epoch=2)
        bus.publish("handoff.enqueued", call_id="abc", reason="explicit")
        await asyncio.sleep(0)
        assert q.qsize() == 2
        first = q.get_nowait()
        assert first["type"] == "audio.barge_in"
        assert "text" not in format_sse(first)
        bus.unsubscribe(sub)

    asyncio.run(run())


def test_operator_traces_and_events_require_operator_auth():
    settings = Settings(profile="local")
    with TestClient(create_app(settings), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        assert c.get("/v1/operator/traces").status_code == 403
        assert c.get("/v1/operator/events").status_code == 403
