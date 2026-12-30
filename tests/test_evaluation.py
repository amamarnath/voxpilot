from evaluation.build_scenarios import build
from evaluation.metrics import calculate
from evaluation.run import evaluate


def test_actual_control_suite():
    cases = build()
    assert len(cases) == 180 and len({r["id"] for r in cases}) == 180
    results = evaluate(cases)
    assert len(results) == 180 and sum(x["wrong_confirmation"] for x in results) == 0
    assert all(g["cases"] == 60 for g in calculate(results).values())
    assert sum(r["passed"] for r in results if r["split"] == "grammar_regression") == 165
