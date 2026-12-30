import pytest

from voxpilot.desk import Conflict, Desk


def test_repeated_resume_recovers_authoritative_receipt(tmp_path):
    pytest.importorskip("langgraph")
    from voxpilot.agent.graph import Agent

    desk = Desk(tmp_path / "desk.sqlite")
    call = desk.create()["call_id"]
    agent = Agent(desk)
    agent.turn(call, "proposal", 0, "Friday 10 AM")
    with pytest.raises(Conflict):
        agent.turn(call, "early", 1, "yes", final=False)
    # Simulate losing the HTTP response after a successful transaction.
    receipt = agent.turn(call, "commit", 1, "yes")
    reopened = Agent(desk)
    assert reopened.turn(call, "commit", 1, "yes") == receipt
    with pytest.raises(Conflict):
        reopened.turn(call, "stale", 1, "yes")
    assert desk.state(call)["booking"] == "fri10"
