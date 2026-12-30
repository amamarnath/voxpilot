"""Synthetic late PCM replay: no actual microphone or speaker latency claims."""

import argparse

from voxpilot.audio.interruptions import VoiceGate
from voxpilot.audio.speaker import frames


def replay(n):
    gate = VoiceGate()
    gate.start(1, 1)
    delayed = list(frames(bytes(960 * n), 1))
    gate.interrupt(2)
    dropped = sum(f.epoch != gate.epoch for f in delayed)
    assert not gate.can_confirm(1, 1) and dropped == n
    return dropped


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--late-chunks", type=int, default=3)
    args = parser.parse_args()
    print(
        "Synthetic replay dropped",
        replay(args.late_chunks),
        "old frames; stale confirmation blocked.",
    )
