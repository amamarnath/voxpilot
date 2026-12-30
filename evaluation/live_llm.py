"""Small, explicitly authorized, fictional live-inference smoke test."""

import argparse
import json
import tempfile
from pathlib import Path
from time import perf_counter

from voxpilot.agent.graph import Agent
from voxpilot.agent.providers import Groq
from voxpilot.config import Settings
from voxpilot.desk import Desk

CASES = [
    ("en", "Would you be able to arrange Saturday at ten AM?", "yes"),
    ("ta", "சனிக்கிழமை காலை பத்து மணிக்கு சேவை கிடைக்குமா", "சரி"),
    ("mix", "Saturday 10 AM ku service arrange pannalama", "aama"),
]


class Measured:
    def __init__(self, provider):
        self.provider = provider
        self.attempts = 0
        self.success = 0
        self.elapsed = []

    def interpret(self, text):
        self.attempts += 1
        start = perf_counter()
        try:
            candidate = self.provider.interpret(text)
            self.success += 1
            return candidate
        finally:
            self.elapsed.append(round((perf_counter() - start) * 1000, 2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorize-external", action="store_true", required=True)
    args = parser.parse_args()
    if not args.authorize_external:
        parser.error("Explicit external approval required.")
    settings = Settings(provider="groq", allow_external=True, stt="off")
    provider = Measured(Groq(settings.llm_key.get_secret_value(), settings.llm_model))
    with tempfile.TemporaryDirectory() as folder:
        desk = Desk(Path(folder) / "live.sqlite")
        agent = Agent(desk, provider)
        rows = []
        for language, text, yes in CASES:
            caller = desk.create()["call_id"]
            before = provider.attempts
            proposed = agent.turn(caller, "p", 0, text)
            assert proposed["booking"] is None
            confirmed = agent.turn(caller, "c", 1, yes)
            rows.append(
                {
                    "language": language,
                    "provider_attempted": provider.attempts > before,
                    "proposal": proposed["pending"],
                    "booking": confirmed["booking"],
                    "passed": proposed["pending"] == "sat10" and confirmed["booking"] == "sat10",
                }
            )
    report = {
        "mode": "live_llm_synthetic_smoke",
        "model": settings.llm_model,
        "cases": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "requests": provider.attempts,
        "successful_responses": provider.success,
        "request_elapsed_ms": provider.elapsed,
        "results": rows,
    }
    path = Path("reports/live_llm_smoke.json")
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if provider.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
