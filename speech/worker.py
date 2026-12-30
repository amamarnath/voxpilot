"""Private stdin/stdout JSON lines. One resident model; no audio saved."""

import argparse
import base64
import json
import sys
import warnings
from asr import ASR, MODEL, REVISION


def out(data):
    print(json.dumps(data, ensure_ascii=True), flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check-model", action="store_true")
    p.add_argument("--device", choices=["cpu"], default="cpu")
    p.add_argument("--compute-type", choices=["int8"], default="int8")
    p.add_argument("--serve", action="store_true")
    args = p.parse_args()
    try:
        asr = ASR(download=args.check_model)
        if args.check_model:
            from vad import check_vad

            check_vad()
            silence = asr.recognize(bytes(16000 * 2))
            assert not silence["text"] and silence["uncertain"]
            out({"ready": True, "model": MODEL, "revision": REVISION, "silence": silence})
            return 0
        out({"ready": True, "model": MODEL, "revision": REVISION})
    except Exception as exc:
        out({"ready": False, "error": type(exc).__name__})
        return 2
    if not args.serve:
        return 0
    for line in sys.stdin:
        try:
            if len(line) > 530000:
                raise ValueError
            req = json.loads(line)
            if set(req) != {"pcm", "language"}:
                raise ValueError
            pcm = base64.b64decode(req["pcm"], validate=True)
            out(asr.recognize(pcm, req["language"]))
        except Exception as exc:
            out({"error": type(exc).__name__})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
