import tempfile
from pathlib import Path

from voxpilot.agent.local import DirectAgent
from voxpilot.desk import Desk


def run():
    with tempfile.TemporaryDirectory() as folder:
        d = Desk(Path(folder) / "events.sqlite")
        c = d.create()["call_id"]
        agent = DirectAgent(d)
        agent.turn(c, "p", 0, "Friday 10 AM")
        # Simulate a lost response after a confirmed durable commit.
        first = agent.turn(c, "c", 1, "yes")
        reopened = DirectAgent(Desk(d.path))
        assert reopened.turn(c, "c", 1, "yes") == first
        return {"booking": first["booking"], "receipt_recovered": True, "version": first["version"]}


if __name__ == "__main__":
    print(run())
