from fastapi.testclient import TestClient

from voxpilot.api.app import create_app
from voxpilot.config import Settings


def test_http_telemetry_no_payload():
    app = create_app(Settings())
    with TestClient(app, base_url="http://127.0.0.1:8012") as client:
        assert client.get("/health").status_code == 200
        events = app.state.telemetry.snapshot()
        assert events[-1]["stage"] == "http"
        assert events[-1]["outcome"] == "ok"
        assert set(events[-1]) == {"trace", "stage", "outcome", "elapsed_ms"}
