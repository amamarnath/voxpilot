"""Development-only comparison of local Whisper decoding settings."""

import json
import time
import wave
from pathlib import Path

import numpy as np

from evaluation.score_asr import score
from speech.asr import ASR
from voxpilot.audio.synthesis import Espeak


def main():
    model = ASR().model
    root = Path("var/fleurs_eval")
    public = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    examples = []
    for row in public:
        with wave.open(str(root / row["file"]), "rb") as w:
            pcm = w.readframes(w.getnframes())
        examples.append(
            (
                row["language"],
                row["reference"],
                np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768,
                "public",
            )
        )
    tts = Espeak()
    for line in (
        Path("evaluation/speech_manifest.example.jsonl").read_text(encoding="utf-8").splitlines()
    ):
        if not line.strip():
            continue
        row = json.loads(line)
        pcm = tts.synthesize(row["reference"], row["language"])
        x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        out = np.interp(np.arange(len(x) * 2 // 3) * 1.5, np.arange(len(x)), x).astype(np.float32)
        examples.append((row["language"], row["reference"], out, "synthetic"))
    results = []
    for name, beam, hint in (
        ("baseline", 1, False),
        ("hint-beam1", 1, True),
        ("hint-beam3", 3, True),
        ("hint-beam5", 5, True),
    ):
        rows = []
        for lang, ref, samples, source in examples:
            start = time.perf_counter()
            forced = lang if lang in ("en", "ta") and (hint or source == "public") else None
            segments, info = model.transcribe(
                samples,
                language=forced,
                beam_size=beam,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 450},
                condition_on_previous_text=False,
                temperature=0.0,
            )
            seg = list(segments)
            text = " ".join(s.text.strip() for s in seg if s.text.strip())
            rows.append(
                {
                    "language": lang,
                    "reference": ref,
                    "transcript": text,
                    "source": source,
                    "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
                    "detected": info.language,
                }
            )
        results.append(
            {
                "profile": name,
                "beam": beam,
                "forced_hint": hint,
                "public": score([r for r in rows if r["source"] == "public"]),
                "synthetic": score([r for r in rows if r["source"] == "synthetic"]),
                "rows": rows,
            }
        )
    Path("reports/local_asr_tuning.json").write_text(
        json.dumps(
            {
                "warning": "Five development clips, not held-out benchmark; no training",
                "profiles": results,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    for r in results:
        print(
            r["profile"],
            [round(x["wer"] * 100, 1) for x in r["public"].values()],
            [round(x["wer"] * 100, 1) for x in r["synthetic"].values()],
            round(sum(x["elapsed_ms"] for x in r["rows"]) / 5, 1),
        )


if __name__ == "__main__":
    main()
