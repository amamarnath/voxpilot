import pytest

from scripts.load_sessions import run
from voxpilot.operations.telemetry import Telemetry


@pytest.mark.parametrize("n", [1, 2, 5])
def test_local_contested_slot(n):
    r = run(n)
    assert r["booked"] == 1 and r["rejected"] == n - 1


def test_redaction_drops_transcript_and_secrets():
    t = Telemetry(limit=2)
    result = t.record(
        trace_id="private-call-id",
        stage="agent",
        outcome="ok",
        elapsed_ms=1,
        transcript="secret transcript",
        api_key="fake-secret",
    )
    text = str(result)
    assert (
        "private-call-id" not in text
        and "secret transcript" not in text
        and "fake-secret" not in text
    )
    assert set(result) == {"trace", "stage", "outcome", "elapsed_ms"}
