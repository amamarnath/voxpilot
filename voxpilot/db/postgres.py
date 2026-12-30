"""Experimental PostgreSQL profile; same deterministic Desk operations.

The global transactional advisory lock is intentionally conservative for this
single-shop demo. Unique DB constraints still protect inventory.
"""

import time
from contextlib import contextmanager

from sqlalchemy import create_engine, text

from voxpilot.desk import Desk

LOCK_ID = 7439021
PG_SCHEMA = [
    "CREATE TABLE IF NOT EXISTS calls(id text PRIMARY KEY, shop text NOT NULL, rev integer NOT NULL DEFAULT 0,pending text,expires double precision,paused integer NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS bookings(shop text NOT NULL,slot text NOT NULL,caller text NOT NULL UNIQUE REFERENCES calls(id),PRIMARY KEY(shop,slot))",
    "CREATE TABLE IF NOT EXISTS events(caller text NOT NULL REFERENCES calls(id),event_id text NOT NULL,fingerprint text NOT NULL,response text NOT NULL,seq bigint GENERATED ALWAYS AS IDENTITY,PRIMARY KEY(caller,event_id))",
]


class Adapter:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, query, args=()):
        parts = query.split("?")
        if len(parts) - 1 != len(args):
            raise ValueError("SQL bind mismatch")
        sql = parts[0] + "".join(f":p{i}" + part for i, part in enumerate(parts[1:]))
        return self.conn.execute(text(sql), {f"p{i}": v for i, v in enumerate(args)}).mappings()


class PostgresDesk(Desk):
    event_order = "seq"

    def __init__(self, url, clock=time.time):
        self.clock = clock
        self.engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=0,
            pool_timeout=3,
            connect_args={"connect_timeout": 3},
        )
        with self.engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_ID})
            for sql in PG_SCHEMA:
                conn.execute(text(sql))

    @contextmanager
    def _write(self):
        with self.engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_ID})
            yield Adapter(conn)

    @contextmanager
    def _read(self):
        with self.engine.connect() as conn:
            yield Adapter(conn)

    def close(self):
        self.engine.dispose()
