import json
from pathlib import Path

POLICY = Path(__file__).resolve().parents[2] / "fixtures" / "shop_policy.json"


def get_policy():
    return json.loads(POLICY.read_text(encoding="utf-8"))
