"""Generate a labeled synthetic regression and deliberately unseen phrase stress set."""

import json
from pathlib import Path

from voxpilot.language import PHRASES

LANGS = ("en", "ta", "mix")
FREE = {
    "en": [
        "Would you be able to arrange Saturday at ten AM?",
        "Could I get the Saturday morning ten AM service?",
        "I'd appreciate a bike service Saturday at 10 AM",
        "Can you put me down for Saturday at 10 AM please",
        "I need the 10 AM service this Saturday",
    ],
    "mix": [
        "Saturday 10 AM ku service arrange pannalama",
        "Saturday morning pathu mani service venum",
        "Bike service Saturday 10 AM la set pannunga please",
        "Saturday 10 AM ku oru slot reserve pannunga",
        "Saturday kaalaila pathu mani ku service kidaikuma",
    ],
    "ta": [
        "சனிக்கிழமை காலை பத்து மணிக்கு சேவை கிடைக்குமா",
        "எனக்கு சனிக்கிழமை காலை 10 மணிக்கு சேவை வேண்டும்",
        "சனிக்கிழமை காலை பத்து மணிக்கு நேரம் ஒதுக்க முடியுமா",
        "சனிக்கிழமை காலை 10 மணிக்கு வண்டி சேவை செய்யலாமா",
        "சனிக்கிழமை காலை பத்து மணிக்கு முன்பதிவு வேண்டும்",
    ],
}


def phrase(lang, action, i, slot=None):
    choices = [
        text
        for text, c in PHRASES.items()
        if c.lang == lang and c.action == action and (slot is None or c.slot == slot)
    ]
    if not choices:
        raise ValueError((lang, action, slot))
    return choices[i % len(choices)]


def build():
    rows = []
    for lang in LANGS:
        for i in range(5):
            q = lambda action, slot=None, lang=lang, i=i: phrase(lang, action, i, slot)
            fri, sat, late = q("slot", "fri10"), q("slot", "sat10"), q("slot", "sat15")
            yes, no, cancel, staff = q("yes"), q("no"), q("cancel"), q("staff")
            families = [
                ("book_friday", [fri, yes], "fri10", 1, False),
                ("book_sat_afternoon", [late, yes], "sat15", 1, False),
                ("replace_proposal", [fri, sat, yes], "sat10", 1, False),
                ("decline", [fri, no], None, 0, False),
                ("cancel", [fri, yes, cancel, yes], None, 2, False),
                ("decline_cancel", [fri, yes, cancel, no], "fri10", 1, False),
                ("move", [fri, yes, sat, yes], "sat10", 2, False),
                ("decline_move", [fri, yes, sat, no], "fri10", 1, False),
                ("yes_without_offer", [yes], None, 0, False),
                ("ambiguity", [fri, "??? uncertain time ???", yes], None, 0, False),
                ("staff", [fri, staff, yes], None, 0, True),
                ("freeform_stress", [FREE[lang][i], yes], "sat10", 1, False),
            ]
            for family, inputs, booking, mutations, handoff in families:
                rows.append(
                    {
                        "id": f"{lang}-{family}-{i + 1}",
                        "family": family,
                        "language": lang,
                        "split": "unseen_phrase_stress"
                        if family == "freeform_stress"
                        else "grammar_regression",
                        "inputs": inputs,
                        "expected": {
                            "booking": booking,
                            "mutations": mutations,
                            "handoff": handoff,
                        },
                    }
                )
    return rows


if __name__ == "__main__":
    rows = build()
    path = Path("evaluation/scenarios.jsonl")
    if path.exists():
        raise SystemExit("Preserve existing labeled suite.")
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    print("Labeled", len(rows), "synthetic cases. Not a real-speech benchmark.")
