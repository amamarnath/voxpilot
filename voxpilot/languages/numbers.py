"""Map exact supported numerals without inventing an ambiguous time."""

import re
import unicodedata

MAPPINGS = {
    "ten": "10",
    "three": "3",
    "pathu": "10",
    "pattu": "10",
    "moonu": "3",
    "\u0baa\u0ba4\u0bcd\u0ba4\u0bc1": "10",
    "\u0bae\u0bc2\u0ba9\u0bcd\u0bb1\u0bc1": "3",
}


def numerals(text):
    text = unicodedata.normalize("NFC", text.casefold())
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    return re.sub(r"\S+", lambda m: MAPPINGS.get(m[0], m[0]), text)
