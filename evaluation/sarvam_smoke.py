"""Bounded Sarvam smoke: three synthetic clips, two public licensed clips, two fictional streamed replies."""

import argparse
import asyncio
import json
import time
import wave
from pathlib import Path

from evaluation.run_asr import downsample
from evaluation.score_asr import score
from voxpilot.audio.recognition import RecognitionError
from voxpilot.audio.sarvam import SarvamSpeech, SarvamTTS
from voxpilot.audio.synthesis import Espeak, SynthesisUnavailable
from voxpilot.config import Settings


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--authorize-external-audio", action="store_true", required=True)
    args = p.parse_args()
    if not args.authorize_external_audio:
        p.error("Explicit approval required.")
    cfg = Settings(stt="sarvam", tts="sarvam", allow_external_audio=True)
    key = cfg.sarvam_key.get_secret_value()
    recognizer = SarvamSpeech(key)
    tts = SarvamTTS(key)
    source = Espeak()
    rows = []
    synthetic = [
        json.loads(x)
        for x in Path("evaluation/speech_manifest.example.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if x.strip()
    ]
    for sample in synthetic:
        audio = downsample(source.synthesize(sample["reference"], sample["language"]))
        rows.append((sample, audio, "synthetic"))
    root = Path("var/fleurs_eval")
    for row in json.loads((root / "manifest.json").read_text(encoding="utf-8")):
        with wave.open(str(root / row["file"]), "rb") as wav:
            pcm = wav.readframes(wav.getnframes())
        rows.append((row, pcm, "public"))
    results = []
    for sample, pcm, group in rows:
        # Incremental actual PCM, no local audio file creation.
        row = {
            "source": group,
            "id": sample["id"],
            "language": sample["language"],
            "reference": sample["reference"],
        }
        partial_count = 0

        async def on_partial(_):
            nonlocal partial_count
            partial_count += 1

        turn = recognizer.begin_stream(
            sample["language"] if sample["language"] in ("en", "ta") else None, on_partial
        )
        try:
            padded = pcm + bytes((-len(pcm)) % 640)
            for pos in range(0, len(padded), 640):
                turn.feed(padded[pos : pos + 640])
                await asyncio.sleep(0.02)
            r = await turn.finish()
            row.update(
                transcript=r.text,
                elapsed_ms=r.elapsed_ms,
                model=r.model,
                partials=partial_count,
                uncertain=r.uncertain,
            )
        except RecognitionError:
            turn.cancel()
            row["status"] = "unavailable"
        results.append(row)
    replies = []
    for lang, text in [
        ("en", "Your fictional bike service appointment is proposed for ten AM."),
        (
            "ta",
            "\u0b89\u0b99\u0bcd\u0b95\u0bb3\u0bcd \u0b9a\u0bc7\u0bb5\u0bc8 \u0ba8\u0bc7\u0bb0\u0bae\u0bcd \u0b95\u0bbe\u0bb2\u0bc8 \u0baa\u0ba4\u0bcd\u0ba4\u0bc1 \u0bae\u0ba3\u0bbf.",
        ),
    ]:
        first = None
        size = 0
        start = time.perf_counter()
        try:
            async for frame in tts.frames(text, lang):
                if first is None:
                    first = round((time.perf_counter() - start) * 1000, 2)
                size += len(frame)
        except SynthesisUnavailable:
            pass
        replies.append({"language": lang, "pcm_bytes": size, "first_frame_ms": first})
    report = {
        "mode": "sarvam_streaming_synthetic_and_licensed_public",
        "warning": "Tiny development comparison; no real user microphone or playback.",
        "public": score([r for r in results if r["source"] == "public"]),
        "synthetic": score([r for r in results if r["source"] == "synthetic"]),
        "results": results,
        "streamed_tts": replies,
    }
    Path("reports/sarvam_smoke.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))
    return (
        0
        if all("transcript" in row for row in results) and all(r["pcm_bytes"] for r in replies)
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
