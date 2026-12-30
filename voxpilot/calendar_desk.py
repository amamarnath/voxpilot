"""Dedicated SQLite schedule ledger; legacy four-slot demo is untouched."""

import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict
from datetime import datetime

from voxpilot.calendar import ZONE, allowed, config, interpret, label, parse_slot, reply, slots
from voxpilot.desk import Desk, UnknownCall

SCHEMA = """
CREATE TABLE IF NOT EXISTS service_calendar_meta(version INTEGER PRIMARY KEY CHECK(version=1));
CREATE TABLE IF NOT EXISTS service_appointments(
  caller TEXT PRIMARY KEY REFERENCES calls(id),
  shop TEXT NOT NULL, slot TEXT NOT NULL, service TEXT NOT NULL,
  starts REAL NOT NULL, ends REAL NOT NULL, bay INTEGER NOT NULL,
  CHECK(ends>starts), CHECK(bay>=1)
);
CREATE INDEX IF NOT EXISTS service_appointments_search ON service_appointments(shop,starts,ends);
"""


class CalendarDesk(Desk):
    def __init__(self, path, clock: Callable = time.time, center=None):
        self.center = center or config()
        super().__init__(path, clock)
        with closing(sqlite3.connect(self.path)) as db:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_calendar_meta'"
            ).fetchone()
            if not exists and db.execute("SELECT 1 FROM calls LIMIT 1").fetchone():
                raise ValueError(
                    "Use a new service-calendar database; existing demo data is untouched."
                )
            db.executescript(SCHEMA)
            db.execute("INSERT OR IGNORE INTO service_calendar_meta VALUES (1)")
            db.commit()

    def _now(self):
        return datetime.fromtimestamp(self.clock(), ZONE)

    def calendar_command(self, text):
        return interpret(text, self.center, self._now())

    def plan_command(self, text, provider=None):
        from voxpilot.agent.contracts import CalendarIntent
        from voxpilot.agent.providers import ProviderUnavailable
        from voxpilot.language import Command

        command = self.calendar_command(text)
        candidate = {"mode": "calendar_policy", "intent": command.action}
        if command.action == "unknown" and hasattr(provider, "interpret_service"):
            try:
                intent = CalendarIntent.model_validate(provider.interpret_service(text))
                candidate = {"mode": "calendar_live_intent", **intent.model_dump()}
                # A model can only suggest non-mutating routes. The calendar and
                # exact affirmative parser remain authoritative for reservations.
                if not intent.needs_clarification and intent.intent in ("staff", "info", "cancel"):
                    command = Command(intent.intent, intent.language)
            except (ProviderUnavailable, ValueError, TypeError):
                candidate = {"mode": "calendar_live_unavailable", "intent": "unknown"}
        return {"candidate": candidate, "command": asdict(command)}

    def send(self, call_id, event_id, version, text):
        return self.send_interpreted(call_id, event_id, version, text, self.calendar_command(text))

    def valid_slot(self, slot):
        return parse_slot(slot, self.center) is not None

    def reply_text(self, code, lang, slot):
        return reply(code, lang, slot, self.center)

    def _booking(self, db, caller):
        return db.execute(
            "SELECT slot FROM service_appointments WHERE caller=?", (caller,)
        ).fetchone()

    def _free_bay(self, db, shop, appt, caller):
        busy = {
            r["bay"]
            for r in db.execute(
                "SELECT bay FROM service_appointments WHERE shop=? AND starts<? AND ends>? AND caller<>?",
                (shop, appt.end.timestamp(), appt.start.timestamp(), caller),
            )
        }
        return next((bay for bay in range(1, self.center.bays + 1) if bay not in busy), None)

    def day_availability(self, call_id, day, service):
        with self._read() as db:
            row = db.execute("SELECT shop FROM calls WHERE id=?", (call_id,)).fetchone()
            if not row:
                raise UnknownCall()
            candidates = slots(self.center, day, service, self._now())
            if not candidates:
                return []
            # One indexed query for the entire requested window, rather than
            # issuing one occupancy query for each possible appointment.
            occupied = list(
                db.execute(
                    "SELECT bay,starts,ends FROM service_appointments "
                    "WHERE shop=? AND starts<? AND ends>? AND caller<>?",
                    (
                        row["shop"],
                        max(item.end.timestamp() for item in candidates),
                        min(item.start.timestamp() for item in candidates),
                        call_id,
                    ),
                )
            )
            available = []
            for item in candidates:
                busy = {
                    b["bay"]
                    for b in occupied
                    if b["starts"] < item.end.timestamp() and b["ends"] > item.start.timestamp()
                }
                if any(bay not in busy for bay in range(1, self.center.bays + 1)):
                    available.append(
                        {
                            "slot": item.slot,
                            "label": label(item.slot, self.center),
                            "start": item.start.isoformat(),
                            "end": item.end.isoformat(),
                        }
                    )
            return available

    def available(self, call_id):
        return [r["slot"] for r in self.day_availability(call_id, self._now().date(), "standard")]

    def _apply(self, db, call, cmd, now):
        caller, shop = call["id"], call["shop"]
        row = self._booking(db, caller)
        current = row["slot"] if row else None
        if call["paused"] or cmd.action == "staff":
            return "HANDOFF", None, None
        if cmd.action == "no":
            return "NO_CHANGE", None, None
        if cmd.action == "info":
            return "OPTIONS", None, None
        if cmd.action == "cancel":
            return ("ASK_CANCEL", "cancel", current) if current else ("NOT_BOOKED", None, None)
        if cmd.action == "slot":
            if current == cmd.slot:
                return "SAME", None, current
            appt = parse_slot(cmd.slot, self.center)
            if (
                not allowed(appt, self.center, self._now())
                or self._free_bay(db, shop, appt, caller) is None
            ):
                return "TAKEN", None, None
            return ("ASK_MOVE" if current else "ASK_BOOK"), cmd.slot, cmd.slot
        if cmd.action != "yes":
            return "CLARIFY", None, None
        proposed = call["pending"]
        if not proposed:
            return "NEED_OFFER", None, None
        if now >= call["expires"]:
            return "EXPIRED", None, None
        if proposed == "cancel":
            db.execute("DELETE FROM service_appointments WHERE caller=?", (caller,))
            return "CANCELLED", None, None
        appt = parse_slot(proposed, self.center)
        if not allowed(appt, self.center, self._now()):
            return "EXPIRED", None, None
        bay = self._free_bay(db, shop, appt, caller)
        if bay is None:
            return "TAKEN", None, None
        values = (proposed, appt.service, appt.start.timestamp(), appt.end.timestamp(), bay, caller)
        if current:
            db.execute(
                "UPDATE service_appointments SET slot=?,service=?,starts=?,ends=?,bay=? WHERE caller=?",
                values,
            )
            return "MOVED", None, proposed
        db.execute(
            "INSERT INTO service_appointments(caller,shop,slot,service,starts,ends,bay) VALUES(?,?,?,?,?,?,?)",
            (caller, shop, *values[:-1]),
        )
        return "BOOKED", None, proposed
