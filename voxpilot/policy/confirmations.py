"""Only exact, deterministic affirmative phrases can reach a commit."""

from datetime import datetime
from zoneinfo import ZoneInfo

from voxpilot.language import SLOTS, Command, parse
from voxpilot.languages.normalize import normalize_slot


def choose(raw, intent):
    direct = parse(raw)
    # The reference parser has precedence for known phrases.
    if direct.action != "unknown":
        return direct
    # Free-form model proposals are not confirmations. No model-derived yes or no.
    if intent.needs_clarification or intent.intent in ("yes", "no", "unknown"):
        return Command("unknown", intent.language)
    if intent.intent == "slot" and intent.slot in SLOTS:
        # The model must be grounded in a recognized exact date and time.
        # Fixed fictional dates, not actual current availability.
        n = normalize_slot(raw, datetime(2027, 1, 7, tzinfo=ZoneInfo("Asia/Kolkata")))
        day = {"fri": "2027-01-08", "sat": "2027-01-09"}[intent.slot[:3]]
        t = {"10": "10:00", "15": "15:00"}[intent.slot[3:]]
        if n.date == day and n.exact_time == t:
            return Command("slot", intent.language, intent.slot)
        return Command("unknown", intent.language)
    if intent.intent in ("cancel", "staff", "info"):
        return Command(intent.intent, intent.language)
    return Command("unknown", intent.language)
