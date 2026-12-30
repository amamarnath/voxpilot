"""Measured, bounded concurrent calendar bookings using fictional callers and local rules."""

import json
import math
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from voxpilot.agent.graph import Agent
from voxpilot.calendar import ZONE
from voxpilot.calendar_desk import CalendarDesk


def percentile(values, q):
    values = sorted(values)
    return round(values[math.ceil(len(values) * q) - 1], 2)


def trial(count):
    with tempfile.TemporaryDirectory(prefix="voxpilot-calendar-load-") as folder:
        desk = CalendarDesk(Path(folder) / "load.sqlite")
        agent = Agent(desk)
        today = datetime.now(ZONE).date()
        date = next(d for d in (today + timedelta(days=i) for i in range(1, 7)) if d.weekday() != 6)
        target = date.isoformat() + "T10:00~standard"
        calls = [desk.create("synthetic-load-shop")["call_id"] for _ in range(count)]
        for c in calls:
            assert agent.turn(c, "proposal", 0, "book " + target)["pending"] == target

        def confirm(c):
            t0 = time.perf_counter()
            result = agent.turn(c, "confirm", 1, "yes")
            elapsed = (time.perf_counter() - t0) * 1000
            replay = agent.turn(c, "confirm", 1, "yes")
            return result, elapsed, replay == result

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=min(8, count)) as workers:
            rows = list(workers.map(confirm, calls))
        duration = (time.perf_counter() - t0) * 1000
        booked = sum(r[0]["booking"] == target for r in rows)
        replayed = sum(r[2] for r in rows)
        safe = booked == min(count, desk.center.bays) and replayed == count
        timings = [r[1] for r in rows]
        return {
            "callers": count,
            "workers": min(8, count),
            "accepted": booked,
            "rejected": count - booked,
            "exact_replays": replayed,
            "confirm_p50_ms": percentile(timings, 0.5),
            "confirm_p95_ms": percentile(timings, 0.95),
            "elapsed_ms": round(duration, 2),
            "passed": safe,
        }


if __name__ == "__main__":
    rows = [trial(count) for count in (1, 5, 20)]
    report = {
        "mode": "local_sqlite_langgraph_synthetic_concurrent_contended_confirmations",
        "limit": "Synthetic text/control benchmark, not voice or production throughput.",
        "results": rows,
        "passed": all(row["passed"] for row in rows),
    }
    Path("reports/calendar_load.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
