"""Pure edit-distance metrics. Never count missing examples as passing."""

import argparse
import json
import unicodedata
from collections import defaultdict
from pathlib import Path


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = nxt
    return row[-1]


def clean(s):
    return " ".join(unicodedata.normalize("NFC", s.casefold()).split())


def score(rows):
    groups = defaultdict(
        lambda: {
            "samples": 0,
            "missing": 0,
            "word_errors": 0,
            "words": 0,
            "char_errors": 0,
            "chars": 0,
        }
    )
    for row in rows:
        g = groups[row["language"]]
        if "transcript" not in row:
            g["missing"] += 1
            continue
        a, b = clean(row["reference"]), clean(row["transcript"])
        g["samples"] += 1
        g["word_errors"] += distance(a.split(), b.split())
        g["words"] += len(a.split())
        g["char_errors"] += distance(a, b)
        g["chars"] += len(a)
    return {
        k: {
            **g,
            "wer": g["word_errors"] / g["words"] if g["words"] else None,
            "cer": g["char_errors"] / g["chars"] if g["chars"] else None,
        }
        for k, g in groups.items()
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("manifest")
    args = p.parse_args()
    rows = [
        json.loads(line)
        for line in Path(args.manifest).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print(json.dumps(score(rows), indent=2))


if __name__ == "__main__":
    main()
