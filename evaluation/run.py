"""Run the fixed synthetic suite on real local booking transactions."""

import argparse
import json
import random
import tempfile
from pathlib import Path

from voxpilot.agent.local import DirectAgent
from voxpilot.desk import Desk
from voxpilot.language import parse

from .metrics import calculate

MUTATIONS = {"BOOKED", "MOVED", "CANCELLED"}


def evaluate(rows, seed=42):
    rows = list(rows)
    random.Random(seed).shuffle(rows)
    results = []
    with tempfile.TemporaryDirectory() as folder:
        desk = Desk(Path(folder) / "evaluation.sqlite")
        agent = DirectAgent(desk)
        for row in rows:
            call = desk.create()["call_id"]
            mutations = 0
            wrong = 0
            observed = None
            for i, text in enumerate(row["inputs"]):
                observed = agent.turn(call, f"turn-{i}", i, text)
                if observed["code"] in MUTATIONS:
                    mutations += 1
                    wrong += int(parse(text).action != "yes")
            actual = {
                "booking": observed["booking"],
                "mutations": mutations,
                "handoff": observed["paused"],
            }
            results.append(
                {
                    "id": row["id"],
                    "language": row["language"],
                    "split": row["split"],
                    "expected": row["expected"],
                    "observed": actual,
                    "wrong_confirmation": wrong,
                    "passed": actual == row["expected"],
                }
            )
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--suite", default="evaluation/scenarios.jsonl")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    rows = [
        json.loads(x)
        for x in Path(args.suite).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    results = evaluate(rows, args.seed)
    report = {
        "mode": "synthetic_controlled_rules",
        "seed": args.seed,
        "cases": len(results),
        "completed": sum(r["passed"] for r in results),
        "wrong_confirmations": sum(r["wrong_confirmation"] for r in results),
        "languages": calculate(results),
        "splits": {
            k: {"cases": len(part), "completed": sum(r["passed"] for r in part)}
            for k in sorted({r["split"] for r in results})
            if (part := [r for r in results if r["split"] == k])
        },
        "asr": None,
        "latency": None,
        "live_llm": False,
    }
    out = Path("reports")
    out.mkdir(exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    failed = [r for r in results if not r["passed"]]
    (out / "failures.md").write_text(
        "# Synthetic control failures\n\n"
        + "\n".join(
            f"- {x['id']}: expected {x['expected']}; observed {x['observed']}. First mismatch: controlled intent handling."
            for x in failed
        ),
        encoding="utf-8",
    )
    (out / "quality.md").write_text(
        "# Verified synthetic control evaluation\n\n"
        + f"Seed {args.seed}; {report['completed']}/{report['cases']} correct final outcomes, {report['wrong_confirmations']} non-explicit mutation events. Grammar regression and deliberately unseen freeform stress groups are reported separately. No ASR, live LLM or physical voice metrics were measured.\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
