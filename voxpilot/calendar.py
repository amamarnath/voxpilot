"""Configurable service-center availability and booking policy, no real service bookings."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from voxpilot.language import MESSAGES, Command, normalize, parse
from voxpilot.languages.dates import DAYS
from voxpilot.languages.numbers import numerals

ZONE = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})~([a-z]{2,20})$")


class Service(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    minutes: int = Field(ge=15, le=240)


class Center(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    timezone: Literal["Asia/Kolkata"]
    bays: int = Field(ge=1, le=20)
    horizon_days: int = Field(ge=1, le=90)
    step_minutes: int = Field(ge=15, le=60)
    workdays: list[int] = Field(min_length=1, max_length=7)
    opens: str
    closes: str
    closed_dates: list[date]
    services: dict[str, Service]

    @model_validator(mode="after")
    def valid(self):
        a, b = time.fromisoformat(self.opens), time.fromisoformat(self.closes)
        if (
            a >= b
            or a.second
            or b.second
            or any(not 0 <= d <= 6 for d in self.workdays)
            or not self.services
        ):
            raise ValueError("Invalid opening hours or services")
        if any(not re.fullmatch("[a-z]{2,20}", k) for k in self.services):
            raise ValueError("Invalid service code")
        if "standard" not in self.services:
            raise ValueError("Standard service is required")
        return self


def config(path=None):
    return Center.model_validate_json(
        Path(path or ROOT / "fixtures/service_center.json").read_text(encoding="utf-8")
    )


@dataclass(frozen=True)
class Appointment:
    slot: str
    service: str
    start: datetime
    end: datetime


def parse_slot(value, center):
    match = ID.fullmatch(value or "")
    if not match:
        return None
    day, clock, service = match.groups()
    if service not in center.services:
        return None
    try:
        start = datetime.combine(date.fromisoformat(day), time.fromisoformat(clock), tzinfo=ZONE)
    except ValueError:
        return None
    return Appointment(
        value, service, start, start + timedelta(minutes=center.services[service].minutes)
    )


def allowed(appt, center, now):
    if not appt:
        return False
    now = now.astimezone(ZONE)
    d = appt.start.date()
    if not now.date() <= d <= now.date() + timedelta(days=center.horizon_days) or appt.start <= now:
        return False
    if d.weekday() not in center.workdays or d in center.closed_dates:
        return False
    begin = datetime.combine(d, time.fromisoformat(center.opens), tzinfo=ZONE)
    end = datetime.combine(d, time.fromisoformat(center.closes), tzinfo=ZONE)
    delta = (appt.start - begin).total_seconds()
    return delta >= 0 and delta % (center.step_minutes * 60) == 0 and appt.end <= end


def slots(center, day, service, now):
    if service not in center.services:
        return []
    start = datetime.combine(day, time.fromisoformat(center.opens), tzinfo=ZONE)
    end = datetime.combine(day, time.fromisoformat(center.closes), tzinfo=ZONE)
    out = []
    while start < end:
        item = parse_slot(start.strftime("%Y-%m-%dT%H:%M") + "~" + service, center)
        if allowed(item, center, now):
            out.append(item)
        start += timedelta(minutes=center.step_minutes)
    return out


def language(text):
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"\b(ku|pannunga|kaalaila|pathu|venum|maathunga|naalaiku)\b", text.lower()):
        return "mix"
    return "en"


def interpret(text, center, now):
    direct = parse(text)
    if normalize(text) in {
        normalize("முன்பதிவு ரத்து செய்"),
        normalize("முன்பதிவை ரத்து செய்"),
        normalize("என் முன்பதிவை ரத்து செய்"),
    }:
        return Command("cancel", "ta")
    if direct.action not in ("slot", "unknown"):
        return direct
    lang = language(text)
    raw = numerals(text).strip().replace("a.m.", "am").replace("p.m.", "pm")
    raw = re.sub(r"(?<=\d)(am|pm)\b", r" \1", raw)
    # A raw slot ID is never a confirmation; it remains a proposal.
    raw_id = raw.removeprefix("book ").strip()
    if len(raw_id) > 10 and raw_id[10] == "t":
        raw_id = raw_id[:10] + "T" + raw_id[11:]
    item = parse_slot(raw_id, center)
    if item:
        return (
            Command("slot", lang, item.slot)
            if allowed(item, center, now)
            else Command("unknown", lang)
        )
    # Avoid guessing when the input contains two choices or a negative request.
    if re.search(r"\b(?:or|not|maybe|either|instead of|don't|do not|no)\b", raw):
        return Command("unknown", lang)
    today = now.astimezone(ZONE).date()
    iso = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", raw)
    found = {
        v for k, v in DAYS.items() if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", raw)
    }
    relative = [
        "tomorrow" in raw or "naalaiku" in raw or "\u0ba8\u0bbe\u0bb3\u0bc8" in raw,
        "today" in raw or "\u0b87\u0ba9\u0bcd\u0bb1\u0bc1" in raw,
    ]
    if len(iso) + len(found) + sum(relative) != 1:
        return Command("unknown", lang)
    try:
        if iso:
            day = date.fromisoformat(iso[0])
        elif relative[0]:
            day = today + timedelta(days=1)
        elif relative[1]:
            day = today
        else:
            delta = (next(iter(found)) - today.weekday()) % 7
            if "next " in raw and delta == 0:
                delta = 7
            day = today + timedelta(days=delta)
    except ValueError:
        return Command("unknown", lang)
    raw = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", raw)
    times = re.findall(r"(?<!\d)(\d{1,2})(?::(\d{2}))?(?!\d)", raw)
    if len(times) != 1:
        return Command("unknown", lang)
    hour = int(times[0][0])
    minute = int(times[0][1] or 0)
    am = bool(
        re.search(r"\b(?:am|a\.m\.|morning|kaalaila)\b", raw) or "\u0b95\u0bbe\u0bb2\u0bc8" in raw
    )
    pm = bool(
        re.search(r"\b(?:pm|p\.m\.|afternoon|evening)\b", raw)
        or "\u0baa\u0bbf\u0bb1\u0bcd\u0baa\u0b95\u0bb2\u0bcd" in raw
    )
    if am and pm or minute >= 60 or hour >= 24 or hour == 0 and (am or pm):
        return Command("unknown", lang)
    if am or pm:
        if not 1 <= hour <= 12:
            return Command("unknown", lang)
        hour = hour % 12 + (12 if pm else 0)
    elif not times[0][1]:
        # 24-hour clock must include minutes, or be explicit AM/PM.
        return Command("unknown", lang)
    service_hits = {k for k in center.services if re.search(r"\b" + re.escape(k) + r"\b", raw)}
    if "oil change" in raw:
        service_hits.add("quick")
    if "inspection" in raw:
        service_hits.add("diagnostic")
    if len(service_hits) > 1:
        return Command("unknown", lang)
    service = next(iter(service_hits), "standard")
    item = parse_slot(f"{day.isoformat()}T{hour:02}:{minute:02}~{service}", center)
    return (
        Command("slot", lang, item.slot) if allowed(item, center, now) else Command("unknown", lang)
    )


def label(slot, center):
    item = parse_slot(slot, center)
    if not item:
        return ""
    return f"{center.services[item.service].name}, {item.start.strftime('%A %d %b %Y %H:%M')} to {item.end.strftime('%H:%M')} IST"


def reply(code, lang, slot, center):
    messages = {
        "OPTIONS": (
            "Tell me a service and date and exact time, for example tomorrow at 10 AM standard service.",
            "\u0b9a\u0bc7\u0bb5\u0bc8, \u0ba4\u0bc7\u0ba4\u0bbf, \u0ba8\u0bc7\u0bb0\u0bae\u0bcd \u0b9a\u0bca\u0bb2\u0bcd\u0bb2\u0bc1\u0b99\u0bcd\u0b95\u0bb3\u0bcd.",
            "Service, date and exact time sollunga, e.g. tomorrow 10 AM standard service.",
        ),
        "CLARIFY": (
            "Please specify one valid date, exact time and service. You can also check availability.",
            "\u0b92\u0bb0\u0bc1 \u0ba4\u0bc7\u0ba4\u0bbf \u0bae\u0bb1\u0bcd\u0bb1\u0bc1\u0bae\u0bcd \u0ba8\u0bc7\u0bb0\u0bae\u0bcd \u0b9a\u0bca\u0bb2\u0bcd\u0bb2\u0bc1\u0b99\u0bcd\u0b95\u0bb3\u0bcd.",
            "Oru date and exact time sollunga.",
        ),
    }
    return (messages.get(code) or MESSAGES[code])[("en", "ta", "mix").index(lang)].format(
        label(slot, center) if slot else ""
    )
