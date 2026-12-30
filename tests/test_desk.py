import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from voxpilot.__main__ import replay
from voxpilot.desk import Conflict, Desk, UnknownCall
from voxpilot.language import parse


class DeskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite"
        self.now = 1000
        self.shop = Desk(self.path, clock=lambda: self.now)
        self.call = self.shop.create("same-shop")

    def turn(self, state, phrase, key=None):
        return self.shop.send(
            state["call_id"], key or f"e{state['version']}", state["version"], phrase
        )

    def flow(self, *phrases):
        state = self.call
        for phrase in phrases:
            state = self.turn(state, phrase)
        return state

    def booked(self):
        db = sqlite3.connect(self.path)
        try:
            return db.execute("SELECT slot FROM bookings ORDER BY slot").fetchall()
        finally:
            db.close()

    def test_fixture_replays(self):
        self.assertEqual(replay(self.shop, emit=lambda _: None), 17)

    def test_slot_alone_does_not_commit(self):
        state = self.flow("Friday morning")
        self.assertEqual(state["pending"], "fri10")
        self.assertEqual(self.booked(), [])

    def test_language_switch_revises_offer(self):
        state = self.flow("Friday at 10 AM", "Wait, Saturday morning ku change pannunga.", "சரி")
        self.assertEqual((state["code"], state["language"]), ("BOOKED", "ta"))
        self.assertEqual(self.booked(), [("sat10",)])

    def test_no_revokes_offer(self):
        state = self.flow("Friday morning", "no", "yes")
        self.assertEqual(state["code"], "NEED_OFFER")
        self.assertIsNone(state["booking"])

    def test_unsupported_reply_clears_earlier_offer(self):
        state = self.flow("Friday morning", "Don't confirm anything", "Yes")
        self.assertIsNone(state["booking"])

    def test_yes_before_any_offer(self):
        self.assertEqual(self.flow("yes")["code"], "NEED_OFFER")

    def test_offer_timeout_at_boundary(self):
        state = self.flow("Friday morning")
        self.now += 120
        self.assertEqual(self.turn(state, "yes")["code"], "EXPIRED")
        self.assertFalse(self.booked())

    def test_expired_move_keeps_original(self):
        state = self.flow("Friday morning", "yes", "Saturday afternoon")
        self.now += 180
        self.assertEqual(self.turn(state, "yes")["booking"], "fri10")

    def test_stale_yes_rejected_after_interruption(self):
        first = self.flow("Friday 10 am")
        latest = self.turn(first, "wait Saturday morning ku change pannunga")
        with self.assertRaises(Conflict):
            self.turn(first, "yes", "late")
        self.assertFalse(self.booked())
        self.assertEqual(self.turn(latest, "yes")["booking"], "sat10")

    def test_double_confirm_replays_one_receipt(self):
        proposal = self.flow("Saturday 3 pm")
        receipt = self.turn(proposal, "yes")
        self.assertEqual(receipt, self.turn(proposal, "yes"))
        self.assertEqual(len(self.booked()), 1)

    def test_reused_request_with_changed_text_is_conflict(self):
        self.flow("Friday morning")
        with self.assertRaises(Conflict):
            self.flow("Saturday morning")

    def test_cancel_must_be_confirmed(self):
        state = self.flow("Friday morning", "yes", "cancel")
        self.assertEqual((state["pending"], state["booking"]), ("cancel", "fri10"))
        self.assertEqual(self.turn(state, "no")["booking"], "fri10")

    def test_cancel_releases_the_slot(self):
        self.flow("Saturday afternoon", "yes", "cancel pannunga", "சரி")
        other = self.shop.create("same-shop")
        self.assertEqual(self.turn(self.turn(other, "Saturday 3PM"), "yes")["code"], "BOOKED")

    def test_cancel_before_booking_does_not_create(self):
        self.assertEqual(self.flow("Friday morning", "cancel")["code"], "NOT_BOOKED")
        self.assertFalse(self.booked())

    def test_moving_releases_original(self):
        self.flow("Friday morning", "yes", "Saturday afternoon", "confirm")
        self.assertEqual(self.booked(), [("sat15",)])

    def test_selecting_same_slot(self):
        self.assertEqual(self.flow("Friday morning", "yes", "Friday 10 am")["code"], "SAME")

    def test_interleaved_move_failure_preserves_original(self):
        state = self.flow("Friday morning", "yes", "Saturday morning")
        other = self.shop.create("same-shop")
        self.turn(self.turn(other, "Saturday 10AM"), "yes")
        result = self.turn(state, "yes")
        self.assertEqual((result["code"], result["booking"]), ("TAKEN", "fri10"))

    def test_two_callers_race_for_last_slot(self):
        a = self.flow("Saturday morning")
        b = self.turn(self.shop.create("same-shop"), "Saturday 10 am")
        barrier = threading.Barrier(2)

        def confirm(state):
            barrier.wait(timeout=5)
            return self.turn(state, "yes")["code"]

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(confirm, (a, b)))
        self.assertEqual(sorted(results), ["BOOKED", "TAKEN"])
        self.assertEqual(self.booked(), [("sat10",)])

    def test_new_call_is_isolated(self):
        self.flow("Saturday 3 pm", "yes")
        independent = self.shop.create()
        self.assertEqual(
            self.turn(self.turn(independent, "Saturday 3 pm"), "yes")["code"], "BOOKED"
        )

    def test_handoff_pauses_future_actions(self):
        state = self.flow("Friday morning", "staff", "yes", "Saturday morning")
        self.assertTrue(state["paused"])
        self.assertFalse(self.booked())
        self.assertIsNone(state["pending"])

    def test_unknown_call(self):
        with self.assertRaises(UnknownCall):
            self.shop.send("0" * 32, "x", 0, "yes")

    def test_invalid_parameters(self):
        for key, version, text in [
            ("", 0, "yes"),
            ("id", False, "yes"),
            ("id", 0, ""),
            ("x", 0, ["yes"]),
            ("x", 0, "y" * 241),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.shop.send(self.call["call_id"], key, version, text)

    def test_reopen_preserves_receipt(self):
        state = self.flow("Friday 10am")
        original = self.turn(state, "yes")
        self.shop = Desk(self.path)
        self.assertEqual(self.turn(state, "yes"), original)

    def test_phrase_grammar_is_closed(self):
        for text in ["yesterday", "yes but no", "Friday 8 am", "3 PM", "not yes", "cancel all"]:
            self.assertEqual(parse(text).action, "unknown")

    def test_case_space_and_tamil_text(self):
        self.assertEqual(parse("   FRIDAY, 10 am!").slot, "fri10")
        self.assertEqual(parse("சனிக்கிழமை காலை 10 மணிக்கு").slot, "sat10")
        self.assertEqual(parse("Saturday 10 AM ku maathunga").lang, "mix")
