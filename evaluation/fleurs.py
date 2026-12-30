"""Fetch only a tiny, licensed public evaluation subset. Never record."""

import argparse
import asyncio
import io
import json
import math
import struct
import wave
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from evaluation.score_asr import score
from voxpilot.audio.recognition import RecognitionError, WorkerClient

DATASET = "google/fleurs"
SOURCE = "https://huggingface.co/datasets/google/fleurs"
ROOT = Path("var/fleurs_eval")


def pcm16_wav(data):
    # Dataset server sometimes delivers 32-bit IEEE float WAV. Convert explicitly.
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("Expected WAV")
    pos = 12
    fmt = None
    samples = None
    while pos + 8 <= len(data):
        kind, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        if pos + size > len(data):
            raise ValueError("Truncated WAV")
        chunk = data[pos : pos + size]
        if kind == b"fmt ":
            fmt = struct.unpack_from("<HHIIHH", chunk)
        elif kind == b"data":
            samples = chunk
        pos += size + (size % 2)
    if not fmt or not samples:
        raise ValueError("Missing WAV chunks")
    code, channels, rate, _, _, bits = fmt
    if channels != 1 or rate != 16000:
        raise ValueError("Unexpected audio format")
    if code == 3 and bits == 32:
        values = struct.unpack("<" + "f" * (len(samples) // 4), samples)
        if not all(math.isfinite(x) for x in values):
            raise ValueError("Invalid float audio")
        samples = struct.pack(
            "<" + "h" * len(values),
            *(round(max(-1, min(32767 / 32768, x)) * 32768) for x in values),
        )
    elif code != 1 or bits != 16:
        raise ValueError("Unsupported WAV encoding")
    if not 640 <= len(samples) <= 384000:
        raise ValueError("Unsupported audio duration")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(samples)
    return out.getvalue()


def fetch():
    ROOT.mkdir(parents=True, exist_ok=True)
    rows = []
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        for lang, config in (("en", "en_us"), ("ta", "ta_in")):
            response = client.get(
                "https://datasets-server.huggingface.co/rows",
                params={
                    "dataset": DATASET,
                    "config": config,
                    "split": "validation",
                    "offset": 0,
                    "length": 5,
                },
            )
            response.raise_for_status()
            candidates = response.json()["rows"]
            row = next(x["row"] for x in candidates if 16000 <= x["row"]["num_samples"] <= 192000)
            src = row["audio"][0]["src"]
            parsed = urlsplit(src)
            if parsed.scheme != "https" or not (
                parsed.hostname == "huggingface.co"
                or parsed.hostname.endswith(".huggingface.co")
                or parsed.hostname.endswith(".hf.co")
            ):
                raise ValueError("Unverified dataset asset host")
            # Public audio only, bounded size. Signed URLs are never stored.
            with client.stream("GET", src) as audio:
                if audio.is_redirect:
                    raise ValueError("Unexpected audio redirect; inspect source.")
                audio.raise_for_status()
                data = bytearray()
                for chunk in audio.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 1500000:
                        raise ValueError("Audio sample exceeds local budget")
            data = pcm16_wav(data)
            file = ROOT / f"{lang}.wav"
            file.write_bytes(data)
            rows.append(
                {
                    "id": str(row["id"]),
                    "language": lang,
                    "reference": row["transcription"],
                    "file": file.name,
                    "source": SOURCE,
                    "dataset": DATASET,
                    "config": config,
                    "split": "validation",
                    "license": "CC BY 4.0",
                }
            )
    (ROOT / "manifest.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Saved {len(rows)} licensed public examples; no microphone.")


async def evaluate(cloud=False):
    rows = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    if cloud:
        from voxpilot.audio.cloud_recognition import GroqSpeech
        from voxpilot.config import Settings

        settings = Settings(stt="groq", allow_external_audio=True)
        worker = GroqSpeech(settings.llm_key.get_secret_value(), settings.speech_model)
    else:
        worker = WorkerClient(timeout=90)
    try:
        for row in rows:
            try:
                with wave.open(str(ROOT / row["file"]), "rb") as w:
                    pcm = w.readframes(w.getnframes())
                t = await worker.recognize(pcm, language=row["language"])
                row.update(
                    transcript=t.text, model=t.model, uncertain=t.uncertain, elapsed_ms=t.elapsed_ms
                )
            except RecognitionError:
                row["status"] = "unavailable"
    finally:
        await worker.close()
    report = {
        "dataset": SOURCE,
        "license": "CC BY 4.0",
        "split": "validation",
        "languages": score(rows),
        "rows": rows,
    }
    filename = "fleurs_smoke_cloud.json" if cloud else "fleurs_smoke.json"
    Path("reports", filename).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report["languages"], indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--evaluate", action="store_true")
    p.add_argument("--cloud", action="store_true")
    p.add_argument("--authorize-external-audio", action="store_true")
    args = p.parse_args()
    if args.cloud and not args.authorize_external_audio:
        p.error("Cloud audio evaluation requires explicit separate approval.")
    if args.fetch:
        fetch()
    if args.evaluate:
        asyncio.run(evaluate(args.cloud))


if __name__ == "__main__":
    main()
