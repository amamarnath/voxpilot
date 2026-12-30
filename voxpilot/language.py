"""Finite phrase list for a synthetic two-day demo. No model is loaded here."""

import re
import unicodedata
from dataclasses import dataclass

# Simulation time is fixed. All labels refer to 8-9 January 2027 in India.
SLOTS = {
    "fri10": ("Friday, 8 January at 10 AM", "வெள்ளிக்கிழமை ஜனவரி 8 காலை 10 மணிக்கு"),
    "fri15": ("Friday, 8 January at 3 PM", "வெள்ளிக்கிழமை ஜனவரி 8 பிற்பகல் 3 மணிக்கு"),
    "sat10": ("Saturday, 9 January at 10 AM", "சனிக்கிழமை ஜனவரி 9 காலை 10 மணிக்கு"),
    "sat15": ("Saturday, 9 January at 3 PM", "சனிக்கிழமை ஜனவரி 9 பிற்பகல் 3 மணிக்கு"),
}


@dataclass(frozen=True)
class Command:
    action: str
    lang: str
    slot: str | None = None


def normalize(text):
    if not isinstance(text, str) or len(text) > 240:
        raise ValueError("Use a short sentence, up to 240 characters.")
    text = unicodedata.normalize("NFC", text.casefold())
    text = " ".join(re.sub(r"[,!?।.…]+", " ", text).split())
    if not text:
        raise ValueError("Enter a phrase.")
    return text


PHRASES = {}


def register(action, lang, phrases, slot=None):
    for phrase in phrases:
        PHRASES[normalize(phrase)] = Command(action, lang, slot)


register("yes", "en", ["yes", "confirm", "yes please", "yes confirm"])
register("yes", "ta", ["சரி", "ஆம்", "ஆமாம்", "உறுதி செய்"])
register("yes", "mix", ["aama", "aamam", "seri", "confirm pannunga"])
register("no", "en", ["no", "no thanks", "never mind"])
register("no", "ta", ["இல்லை", "வேண்டாம்"])
register("no", "mix", ["illa", "vendam", "venam"])
register("cancel", "en", ["cancel", "cancel booking", "cancel my appointment"])
register("cancel", "ta", ["ரத்து செய்", "முன்பதிவை ரத்து செய்"])
register("cancel", "mix", ["cancel pannunga"])
register("staff", "en", ["human", "staff", "agent", "talk to a person", "get help"])
register("staff", "ta", ["உதவி வேண்டும்", "ஊழியரிடம் பேச வேண்டும்"])
register("staff", "mix", ["staff kitta pesanum"])
register("info", "en", ["availability", "show slots", "book a bike service", "bike service", "hi"])
register("info", "ta", ["வணக்கம்", "நேரம் என்ன", "நேரம்"])
register("info", "mix", ["bike service venum"])
for code, (english, tamil) in SLOTS.items():
    day = "Friday" if code.startswith("fri") else "Saturday"
    weekday = "வெள்ளிக்கிழமை" if code.startswith("fri") else "சனிக்கிழமை"
    am = code.endswith("10")
    time = "10 AM" if am else "3 PM"
    part = "morning" if am else "afternoon"
    local_time = "காலை 10 மணிக்கு" if am else "பிற்பகல் 3 மணிக்கு"
    common = [
        f"{day} {time}",
        f"{day} at {time}",
        f"{day} {part}",
        f"{day} {time.replace(' ', '')}",
        english,
    ]
    register(
        "slot",
        "en",
        common
        + [
            f"{verb} {p}"
            for p in common
            for verb in ("book", "book for", "book a bike service for", "move to", "change to")
        ],
        code,
    )
    register(
        "slot",
        "ta",
        [
            tamil,
            f"{weekday} {local_time}",
            f"{weekday} {local_time} மாற்றுங்கள்",
            f"{weekday} {local_time} வேண்டும்",
        ],
        code,
    )
    register(
        "slot",
        "mix",
        [
            f"{day} {part} ku change pannunga",
            f"wait {day} {part} ku change pannunga",
            f"{day} {time} ku maathunga",
            f"{day} {time} ku book pannunga",
        ],
        code,
    )
register("slot", "mix", ["Friday vendaam Saturday kaalaila pathu manikku maathunga"], "sat10")


def parse(text):
    cleaned = normalize(text)
    fallback = "ta" if re.search("[\u0b80-\u0bff]", cleaned) else "en"
    return PHRASES.get(cleaned, Command("unknown", fallback))


# The reply is selected only after the booking transaction has produced a result.
MESSAGES = {
    "OPTIONS": (
        "Choose Friday or Saturday at 10 AM or 3 PM.",
        "வெள்ளி அல்லது சனி காலை 10 மணி அல்லது பிற்பகல் 3 மணியைத் தேர்வு செய்யுங்கள்.",
        "Friday illa Saturday, 10 AM illa 3 PM. Endha slot venum?",
    ),
    "ASK_BOOK": (
        "Book your bike service for {}?",
        "{} பைக் சர்வீஸ் முன்பதிவு செய்யலாமா?",
        "{} ku bike service book pannalama?",
    ),
    "ASK_MOVE": (
        "Move your existing booking to {}?",
        "{} முன்பதிவை மாற்றலாமா?",
        "Unga booking ah {} ku maathalama?",
    ),
    "ASK_CANCEL": (
        "Cancel your confirmed booking for {}?",
        "{} உள்ள முன்பதிவை ரத்து செய்யலாமா?",
        "{} booking ah cancel pannalama?",
    ),
    "BOOKED": (
        "Booked for {}. Your service is confirmed in this demo.",
        "{} பைக் சர்வீஸ் முன்பதிவு உறுதி செய்யப்பட்டது.",
        "{} ku booking confirm aachu.",
    ),
    "MOVED": (
        "Moved to {}. Your previous slot has been released.",
        "{} முன்பதிவு மாற்றப்பட்டது.",
        "{} ku booking maathiyaachu.",
    ),
    "CANCELLED": ("Booking cancelled.", "முன்பதிவு ரத்து செய்யப்பட்டது.", "Booking cancel aachu."),
    "NO_CHANGE": ("No changes made.", "எந்த மாற்றமும் செய்யவில்லை.", "Change edhuvum illa."),
    "NOT_BOOKED": (
        "There is no confirmed booking to cancel.",
        "ரத்து செய்ய முன்பதிவு இல்லை.",
        "Cancel panna booking illa.",
    ),
    "SAME": ("You already have {}.", "{} ஏற்கனவே முன்பதிவு செய்துள்ளீர்கள்.", "{} already booked."),
    "TAKEN": (
        "That time is taken. Your existing booking is unchanged. Pick another slot.",
        "அந்த நேரம் கிடைக்கவில்லை. வேறு நேரம் தேர்வு செய்யுங்கள்.",
        "Andha slot available illa. Vera time select pannunga.",
    ),
    "NEED_OFFER": (
        "Choose a time or request a cancellation before confirming.",
        "முதலில் நேரத்தைத் தேர்வு செய்யுங்கள் அல்லது ரத்து செய்யக் கேளுங்கள்.",
        "Mudhala time select pannunga, illa cancel nu sollunga.",
    ),
    "EXPIRED": (
        "That proposal expired. Please choose again.",
        "நேரம் முடிந்தது. மீண்டும் தேர்வு செய்யுங்கள்.",
        "Time mudinjiduchu. Thirumba select pannunga.",
    ),
    "CLARIFY": (
        "I couldn't match that phrase. Try a time below, or ask for staff.",
        "புரியவில்லை. கீழே ஒரு நேரத்தைத் தேர்வு செய்யுங்கள்.",
        "Puriyala. Oru time select pannunga.",
    ),
    "HANDOFF": (
        "This demo call is paused for staff review. No person has been contacted.",
        "உதவி கோரிக்கை பதிவானது. யாருக்கும் அனுப்பப்படவில்லை.",
        "Demo request save aachu. Yaarukkum anuppala.",
    ),
}


def reply(code, lang, slot):
    label = SLOTS[slot][int(lang == "ta")] if slot else ""
    return MESSAGES[code][("en", "ta", "mix").index(lang)].format(label)
