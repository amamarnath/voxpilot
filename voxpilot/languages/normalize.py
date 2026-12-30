import re
from dataclasses import dataclass
from datetime import datetime, time

from .dates import ZONE, resolve_date
from .numbers import numerals


@dataclass(frozen=True)
class Normalized:
    raw: str
    normalized: str
    date: str | None
    exact_time: str | None
    ambiguity: str | None


def normalize_slot(text, now=None):
    now = now or datetime.now(ZONE)
    n = numerals(text)
    date = resolve_date(n, now)
    times = set(re.findall(r"(?<!\d)(\d{1,2})(?::\d{2})?(?!\d)", n))
    am = any(x in n for x in ("am", "morning", "kaalaila", "\u0b95\u0bbe\u0bb2\u0bc8"))
    pm = any(
        x in n for x in ("pm", "afternoon", "\u0baa\u0bbf\u0bb1\u0bcd\u0baa\u0b95\u0bb2\u0bcd")
    )
    reason = None
    exact = None
    if not date:
        reason = "missing or ambiguous date"
    elif len(times) != 1 or (am and pm):
        reason = "ambiguous or missing time"
    # Nonzero minutes do not map to a fixed demo slot.
    elif re.search(r":(?!00)\d{2}", n):
        reason = "unsupported minute"
    else:
        h = int(next(iter(times)))
        if h == 10 and am and not pm:
            exact = "10:00"
        elif h == 3 and pm and not am or h == 15 and not am:
            exact = "15:00"
        else:
            reason = "unsupported or ambiguous time"
        if exact:
            dt = datetime.combine(date, time.fromisoformat(exact), tzinfo=ZONE)
            if dt <= now.astimezone(ZONE):
                exact = None
                reason = "past slot"
    return Normalized(text, n, date.isoformat() if date else None, exact, reason)
