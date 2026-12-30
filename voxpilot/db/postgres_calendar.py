"""PostgreSQL rolling-calendar variant. Requires dedicated opt-in integration DB."""

import time

from sqlalchemy import text

from voxpilot.calendar import config
from voxpilot.calendar_desk import CalendarDesk
from voxpilot.db.postgres import LOCK_ID, PostgresDesk

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS service_calendar_meta(version integer PRIMARY KEY CHECK(version=1))",
    "CREATE TABLE IF NOT EXISTS service_appointments(caller text PRIMARY KEY REFERENCES calls(id),shop text NOT NULL,slot text NOT NULL,service text NOT NULL,starts double precision NOT NULL,ends double precision NOT NULL,bay integer NOT NULL,CHECK(ends>starts),CHECK(bay>=1))",
    "CREATE INDEX IF NOT EXISTS service_appointments_search ON service_appointments(shop,starts,ends)",
]


class PostgresCalendarDesk(CalendarDesk, PostgresDesk):
    event_order = "seq"

    def __init__(self, url, clock=time.time, center=None):
        self.center = center or config()
        PostgresDesk.__init__(self, url, clock)
        try:
            with self.engine.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_ID})
                exists = conn.execute(text("SELECT to_regclass('service_calendar_meta')")).scalar()
                if not exists and conn.execute(text("SELECT 1 FROM calls LIMIT 1")).first():
                    raise ValueError("Use a dedicated new service calendar database.")
                for statement in SCHEMA:
                    conn.execute(text(statement))
                conn.execute(
                    text("INSERT INTO service_calendar_meta VALUES (1) ON CONFLICT DO NOTHING")
                )
        except Exception:
            self.engine.dispose()
            raise
