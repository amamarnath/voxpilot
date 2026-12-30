"""Command line entry point. All three modes use a temporary synthetic shop."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .desk import Desk
from .server import server_for

ROOT = Path(__file__).resolve().parents[1]


def replay(desk, emit=print):
    scenarios = json.loads((ROOT / "examples" / "dialogues.json").read_text(encoding="utf-8"))
    count = 0
    for case in scenarios:
        emit("\n" + case["name"])
        state = desk.create()
        for i, row in enumerate(case["turns"], 1):
            text, *expected = row
            state = desk.send(state["call_id"], str(i), state["version"], text)
            actual = [state[k] for k in ("code", "booking", "pending", "language")]
            if actual != expected:
                raise RuntimeError(f"Unexpected result for {text!r}: {actual} != {expected}")
            emit(f"  You: {text}")
            emit(f"  Vox: {state['reply']}   [{state['code']}]")
            count += 1
    emit(f"\n{len(scenarios)} scenarios, {count} verified turns.")
    return count


def main():
    parser = argparse.ArgumentParser(description="VoxPilot | local bike-service simulation")
    parser.add_argument("mode", choices=["demo", "serve", "chat"], nargs="?", default="demo")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="voxpilot_") as folder:
        desk = Desk(Path(folder) / "demo.sqlite")
        if args.mode == "demo":
            replay(desk)
        elif args.mode == "chat":
            state = desk.create()
            print("Type a time, then yes, no, cancel or staff. Use /quit to exit.")
            print(state["reply"])
            while not state["paused"]:
                text = input("You > ").strip()
                if text == "/quit":
                    return
                if not text:
                    continue
                try:
                    state = desk.send(
                        state["call_id"], str(state["version"]), state["version"], text
                    )
                except ValueError as exc:
                    print(str(exc))
                    continue
                print("Vox >", state["reply"], "| confirmed slot:", state["booking"] or "none")
        else:
            with server_for(desk, args.port) as server:
                print(
                    f"Open http://127.0.0.1:{server.server_port}/ in a browser. "
                    "Press Ctrl+C to stop.",
                    flush=True,
                )
                server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nDemo stopped.")
