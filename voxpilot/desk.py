"""A small, persistent booking simulator. One SQLite transaction per event."""

import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager

from .language import SLOTS, normalize, parse, reply

TTL_SECONDS = 120
SCHEMA = """
CREATE TABLE IF NOT EXISTS calls(
    id TEXT PRIMARY KEY, shop TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 0,
    pending TEXT, expires REAL, paused INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bookings(
    shop TEXT NOT NULL, slot TEXT NOT NULL, caller TEXT NOT NULL UNIQUE REFERENCES calls(id),
    PRIMARY KEY (shop, slot)
);
CREATE TABLE IF NOT EXISTS events(
    caller TEXT NOT NULL REFERENCES calls(id), event_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(caller, event_id)
);
"""


class Conflict(Exception):
    """The client reused a request ID or answered an obsolete proposal."""


class UnknownCall(Exception):
    """This simulation does not exist."""


class Desk:
    event_order = "rowid"

    def __init__(self, path, clock=time.time):
        self.path = str(path)
        self.clock = clock
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self.path, timeout=5, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise

    @contextmanager
    def _read(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.row_factory = sqlite3.Row
            yield db

    def valid_slot(self, slot):
        return slot in SLOTS

    def reply_text(self, code, language, slot):
        return reply(code, language, slot)

    def _booking(self, db, caller):
        return db.execute("SELECT slot FROM bookings WHERE caller=?", (caller,)).fetchone()

    def create(self, shop=None):
        # Browsers get an isolated sandbox. Tests may share a shop to race two calls.
        call_id = uuid.uuid4().hex
        with self._write() as db:
            db.execute("INSERT INTO calls(id,shop) VALUES (?,?)", (call_id, shop or call_id))
        return {
            "call_id": call_id,
            "version": 0,
            "booking": None,
            "pending": None,
            "paused": False,
            "language": "en",
            "code": "OPTIONS",
            "reply": self.reply_text("OPTIONS", "en", None),
        }

    def create_owned(self, customer):
        """Atomically bind a verified synthetic customer to one durable call."""
        with self._write() as db:
            row = db.execute(
                "SELECT call_id FROM vp_call_owners WHERE customer=?", (customer,)
            ).fetchone()
            if row:
                call_id = row["call_id"]
            else:
                call_id = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO calls(id,shop) VALUES (?,?)", (call_id, "persistent-demo-shop")
                )
                db.execute(
                    "INSERT INTO vp_call_owners(customer,call_id) VALUES (?,?)", (customer, call_id)
                )
        return self.state(call_id)

    def state(self, call_id):
        """Recover the current immutable receipt without changing the booking."""
        if not isinstance(call_id, str) or not re.fullmatch("[0-9a-f]{32}", call_id):
            raise ValueError("Invalid call ID.")
        with self._read() as db:
            call = db.execute("SELECT rev FROM calls WHERE id=?", (call_id,)).fetchone()
            if call is None:
                raise UnknownCall
            latest = db.execute(
                f"SELECT response FROM events WHERE caller=? ORDER BY {self.event_order} DESC LIMIT 1",
                (call_id,),
            ).fetchone()
            if latest:
                return json.loads(latest["response"])
        return {
            "call_id": call_id,
            "version": 0,
            "booking": None,
            "pending": None,
            "paused": False,
            "language": "en",
            "code": "OPTIONS",
            "reply": self.reply_text("OPTIONS", "en", None),
        }

    @staticmethod
    def fingerprint(version, text):
        return hashlib.sha256(
            json.dumps([version, normalize(text)], ensure_ascii=False).encode("utf-8")
        ).hexdigest()

    def replay(self, call_id, event_id, version, text):
        fingerprint = self.fingerprint(version, text)
        with self._read() as db:
            old = db.execute(
                "SELECT * FROM events WHERE caller=? AND event_id=?", (call_id, event_id)
            ).fetchone()
            if old:
                if old["fingerprint"] != fingerprint:
                    raise Conflict("Event ID reused for different content.")
                return json.loads(old["response"])
        return None

    def history(self, call_id):
        """Redacted operator timeline: no raw user transcript or tool payload."""
        with self._read() as db:
            rows = db.execute(
                f"SELECT response FROM events WHERE caller=? ORDER BY {self.event_order}",
                (call_id,),
            ).fetchall()
        keep = ("version", "code", "language", "pending", "booking", "paused")
        return [
            {k: result[k] for k in keep} for row in rows for result in [json.loads(row["response"])]
        ]

    def available(self, call_id):
        with self._read() as db:
            row = db.execute("SELECT shop FROM calls WHERE id=?", (call_id,)).fetchone()
            if not row:
                raise UnknownCall
            taken = {
                r["slot"]
                for r in db.execute("SELECT slot FROM bookings WHERE shop=?", (row["shop"],))
            }
            return [slot for slot in SLOTS if slot not in taken]

    def send(self, call_id, event_id, version, text):
        return self.send_interpreted(call_id, event_id, version, text, parse(text))

    def send_interpreted(self, call_id, event_id, version, text, command):
        # Only the exact deterministic grammar may authorize a confirmation.
        if command.action not in {
            "yes",
            "no",
            "slot",
            "cancel",
            "info",
            "staff",
            "unknown",
        } or command.lang not in {"en", "ta", "mix"}:
            raise ValueError("Invalid interpreted command.")
        if command.action == "slot" and not self.valid_slot(command.slot):
            raise ValueError("Unknown slot.")
        if command.action == "yes" and parse(text).action != "yes":
            raise Conflict("Confirmation not explicitly provided.")
        if not isinstance(call_id, str) or not re.fullmatch("[0-9a-f]{32}", call_id):
            raise ValueError("Invalid call ID.")
        if not isinstance(event_id, str) or not re.fullmatch("[A-Za-z0-9_-]{1,64}", event_id):
            raise ValueError("Invalid event ID.")
        if type(version) is not int or not 0 <= version <= 1_000_000:
            raise ValueError("Invalid version.")
        fingerprint = self.fingerprint(version, text)
        with self._write() as db:
            call = db.execute("SELECT * FROM calls WHERE id=?", (call_id,)).fetchone()
            if call is None:
                raise UnknownCall
            old = db.execute(
                "SELECT * FROM events WHERE caller=? AND event_id=?", (call_id, event_id)
            ).fetchone()
            if old:
                if fingerprint != old["fingerprint"]:
                    raise Conflict("This event ID already refers to a different turn.")
                return json.loads(old["response"])
            if call["rev"] != version:
                raise Conflict("This reply belongs to an older turn. Check the latest proposal.")
            now = self.clock()
            code, pending, voice_slot = self._apply(db, call, command, now)
            paused = code == "HANDOFF"
            expires = now + TTL_SECONDS if pending else None
            db.execute(
                "UPDATE calls SET rev=?, pending=?, expires=?, paused=? WHERE id=?",
                (version + 1, pending, expires, int(paused), call_id),
            )
            actual = self._booking(db, call_id)
            response = {
                "call_id": call_id,
                "version": version + 1,
                "code": code,
                "language": command.lang,
                "reply": self.reply_text(code, command.lang, voice_slot),
                "booking": actual["slot"] if actual else None,
                "pending": pending,
                "paused": paused,
            }
            db.execute(
                "INSERT INTO events(caller,event_id,fingerprint,response) VALUES (?,?,?,?)",
                (call_id, event_id, fingerprint, json.dumps(response)),
            )
        return response

    @staticmethod
    def _apply(db, call, cmd, now):
        caller, shop = call["id"], call["shop"]

        def occupied(slot):
            return (
                db.execute(
                    "SELECT 1 FROM bookings WHERE shop=? AND slot=?", (shop, slot)
                ).fetchone()
                is not None
            )

        row = db.execute("SELECT slot FROM bookings WHERE caller=?", (caller,)).fetchone()
        current = row["slot"] if row else None
        if call["paused"] or cmd.action == "staff":
            return "HANDOFF", None, None
        if cmd.action == "no":
            return "NO_CHANGE", None, None
        if cmd.action == "info":
            return "OPTIONS", None, None
        if cmd.action == "cancel":
            if not current:
                return "NOT_BOOKED", None, None
            return "ASK_CANCEL", "cancel", current
        if cmd.action == "slot":
            if current == cmd.slot:
                return "SAME", None, current
            if occupied(cmd.slot):
                return "TAKEN", None, None
            return ("ASK_MOVE" if current else "ASK_BOOK"), cmd.slot, cmd.slot
        if cmd.action != "yes":
            # An ambiguous utterance invalidates a proposal. A later yes cannot revive it.
            return "CLARIFY", None, None
        proposed = call["pending"]
        if not proposed:
            return "NEED_OFFER", None, None
        if now >= call["expires"]:
            return "EXPIRED", None, None
        if proposed == "cancel":
            db.execute("DELETE FROM bookings WHERE caller=?", (caller,))
            return "CANCELLED", None, None
        if proposed not in SLOTS:
            raise ValueError("Invalid stored proposal.")
        if occupied(proposed):
            return "TAKEN", None, None
        if current:
            db.execute("UPDATE bookings SET slot=? WHERE caller=?", (proposed, caller))
            return "MOVED", None, proposed
        db.execute("INSERT INTO bookings VALUES (?,?,?)", (shop, proposed, caller))
        return "BOOKED", None, proposed
