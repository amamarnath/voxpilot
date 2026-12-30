"""Run only against a dedicated, fresh PostgreSQL service-calendar test DB."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.mark.skipif(
    not os.environ.get("VOXPILOT_PG_CALENDAR_TEST_URL"),
    reason="dedicated PostgreSQL service calendar DB unavailable",
)
def test_postgres_calendar_capacity():
    from datetime import timedelta

    from voxpilot.db.postgres_calendar import PostgresCalendarDesk

    d = PostgresCalendarDesk(os.environ["VOXPILOT_PG_CALENDAR_TEST_URL"])
    try:
        day = next(
            x
            for x in (d._now().date() + timedelta(days=i) for i in range(1, 7))
            if x.weekday() != 6
        )
        shop = "test-" + uuid.uuid4().hex
        ids = [d.create(shop)["call_id"] for _ in range(3)]
        slot = day.isoformat() + "T10:00~standard"
        for c in ids:
            assert d.send(c, "proposal", 0, "book " + slot)["pending"] == slot
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda c: d.send(c, "confirm", 1, "yes"), ids))
        assert sum(x["booking"] == slot for x in results) == 2
        assert d.send(ids[0], "confirm", 1, "yes") == results[0]
    finally:
        d.close()
