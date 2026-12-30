"""Verify M0 without a model download, microphone, or remote service."""

import argparse
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from voxpilot.__main__ import replay
from voxpilot.desk import Desk


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-node", action="store_true")
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromNames(["tests.test_desk", "tests.test_server"])
    check = unittest.TextTestRunner(verbosity=1).run(suite)
    if not check.wasSuccessful() or check.testsRun < 30 or check.skipped:
        return 1
    with tempfile.TemporaryDirectory() as folder:
        count = replay(Desk(Path(folder) / "replay.sqlite"), emit=lambda _: None)
    print(f"Core passed. {check.testsRun} Python tests and {count} scenario turns.", flush=True)
    node = shutil.which("node")
    if not node:
        print("Node not found. Voice adapter tests skipped.")
        return 2 if args.require_node else 0
    subprocess.run([node, "--check", "voxpilot/web/app.mjs"], check=True)
    subprocess.run([node, "--test", "qa/voice.test.mjs"], check=True)
    print("M0 verified. Voice adapter tests use simulated browser events.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
