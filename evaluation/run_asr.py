"""Synthetic local TTS-to-ASR smoke test, not a human speech benchmark."""

import argparse
import asyncio
import json
import struct
from pathlib import Path

from evaluation.score_asr import score
from voxpilot.audio.recognition import RecognitionError, WorkerClient
from voxpilot.audio.synthesis import Espeak, SynthesisUnavailable
from voxpilot.config import Settings


def downsample(pcm):
    samples = struct.unpack("<" + "h" * (len(pcm) // 2), pcm)
    output = []
    for i in range(len(samples) * 2 // 3):
        j, frac = divmod(i * 3, 2)
        output.append(
            samples[j] if not frac else (samples[j] + samples[min(j + 1, len(samples) - 1)]) // 2
        )
    return struct.pack("<" + "h" * len(output), *output)


async def evaluate(cloud=False):
    if cloud:
        from voxpilot.audio.cloud_recognition import GroqSpeech

        s = Settings(stt="groq", allow_external_audio=True)
        worker = GroqSpeech(s.llm_key.get_secret_value(), s.speech_model)
    else:
        worker = WorkerClient(timeout=90)
    source = Espeak()
    samples = [
        json.loads(line)
        for line in Path("evaluation/speech_manifest.example.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    rows = []
    try:
        for item in samples:
            row = {"id": item["id"], "language": item["language"], "reference": item["reference"]}
            try:
                pcm = downsample(source.synthesize(item["reference"], item["language"]))
                transcript = await worker.recognize(pcm, language=None)
                row.update(
                    transcript=transcript.text,
                    uncertain=transcript.uncertain,
                    elapsed_ms=transcript.elapsed_ms,
                    model=transcript.model,
                )
            except (RecognitionError, SynthesisUnavailable):
                row["status"] = "unavailable"
            rows.append(row)
        try:
            quiet = await worker.recognize(bytes(32000))
            silence = {"observed": True, "empty": not quiet.text, "uncertain": quiet.uncertain}
        except RecognitionError:
            silence = {"observed": False}
    finally:
        await worker.close()
    return {
        "mode": "synthetic_espeak_cloud" if cloud else "synthetic_espeak_local",
        "warning": "Synthetic pronunciation only; not actual human voice accuracy.",
        "languages": score(rows),
        "silence": silence,
        "rows": rows,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cloud", action="store_true")
    p.add_argument("--authorize-external-audio", action="store_true")
    args = p.parse_args()
    if args.cloud and not args.authorize_external_audio:
        p.error("Cloud speech requires explicit separate approval even for synthetic WAV.")
    result = asyncio.run(evaluate(args.cloud))
    suffix = "cloud" if args.cloud else "local"
    out = Path("reports") / f"asr_smoke_{suffix}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if all("transcript" in row for row in result["rows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
