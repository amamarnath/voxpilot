"""Repeatable local control load, not audio inference throughput."""

import argparse
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from voxpilot.desk import Desk


def run(sessions):
    if sessions not in (1, 2, 5):
        raise ValueError("use 1, 2 or 5 synthetic sessions")
    with tempfile.TemporaryDirectory() as folder:
        desk = Desk(Path(folder) / "load.sqlite")
        start = time.perf_counter()
        calls = [desk.create("shared-capacity")["call_id"] for _ in range(sessions)]

        def compete(call):
            desk.send(call, "p", 0, "Friday 10 AM")
            return desk.send(call, "c", 1, "yes")

        with ThreadPoolExecutor(max_workers=sessions) as pool:
            results = list(pool.map(compete, calls))
        booked = sum(r["booking"] == "fri10" for r in results)
        assert booked == 1
        return {
            "mode": "local SQLite synthetic control",
            "sessions": sessions,
            "booked": booked,
            "rejected": sessions - booked,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sessions", type=int, default=5)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    print(json.dumps(run(args.sessions), indent=2))
