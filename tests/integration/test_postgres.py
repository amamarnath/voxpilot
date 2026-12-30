"""Opt-in dedicated disposable PostgreSQL database only; never run on user data."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.mark.skipif(
    not os.environ.get("VOXPILOT_PG_TEST_URL"), reason="dedicated PostgreSQL runtime unavailable"
)
def test_postgres_contested_slot_and_replay():
    from voxpilot.db.postgres import PostgresDesk

    d = PostgresDesk(os.environ["VOXPILOT_PG_TEST_URL"])
    try:
        shop = "test-" + uuid.uuid4().hex
        ids = [d.create(shop)["call_id"] for _ in range(2)]
        for c in ids:
            d.send(c, "p", 0, "Friday 10 AM")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda c: d.send(c, "c", 1, "yes"), ids))
        assert sum(r["booking"] == "fri10" for r in results) == 1
        assert d.send(ids[0], "c", 1, "yes") == results[0]
    finally:
        d.close()
