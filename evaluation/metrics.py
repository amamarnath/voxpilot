from collections import defaultdict


def calculate(results):
    langs = defaultdict(
        lambda: {"cases": 0, "completed": 0, "wrong_confirmation": 0, "mutations": 0}
    )
    for r in results:
        g = langs[r["language"]]
        g["cases"] += 1
        g["completed"] += int(r["passed"])
        g["wrong_confirmation"] += r["wrong_confirmation"]
        g["mutations"] += r["observed"]["mutations"]
    return {
        k: {**v, "completion": v["completed"] / v["cases"] if v["cases"] else None}
        for k, v in langs.items()
    }
