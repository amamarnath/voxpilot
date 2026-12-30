from datetime import timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Kolkata")
DAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
    "\u0bb5\u0bc6\u0bb3\u0bcd\u0bb3\u0bbf": 4,
    "\u0b9a\u0ba9\u0bbf\u0b95\u0bcd\u0b95\u0bbf\u0bb4\u0bae\u0bc8": 5,
    "velli": 4,
    "sani": 5,
}


def resolve_date(text, now):
    local = now.astimezone(ZONE)
    found = {value for key, value in DAYS.items() if key in text}
    if "tomorrow" in text:
        if found:
            return None
        return local.date() + timedelta(days=1)
    if len(found) != 1:
        return None
    target = found.pop()
    delta = (target - local.weekday()) % 7
    if "next" in text and delta == 0:
        delta = 7
    return local.date() + timedelta(days=delta)
