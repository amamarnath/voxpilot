"""Local Whisper tiny CPU inference, pinned public MIT model."""

import math
import time
from pathlib import Path

MODEL = "Systran/faster-whisper-tiny"
REVISION = "d90ca5fe260221311c53c58e660288d3deb8d356"


def model_path(download=False):
    from huggingface_hub import snapshot_download

    return snapshot_download(
        repo_id=MODEL,
        revision=REVISION,
        allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
        local_files_only=not download,
    )


class ASR:
    def __init__(self, download=False):
        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            model_path(download),
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            num_workers=1,
            local_files_only=True,
        )

    def recognize(self, pcm, language=None):
        import numpy as np

        if len(pcm) % 2 or len(pcm) > 384000 or len(pcm) < 640:
            raise ValueError("bad PCM")
        started = time.perf_counter()
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        # Synthetic silence should not be hallucinated into speech.
        if float(np.max(np.abs(samples))) < 0.003:
            return self.result("", "unknown", 0.0, True, started)
        segments, info = self.model.transcribe(
            samples,
            language=language if language in ("ta", "en") else None,
            beam_size=1,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 450},
            condition_on_previous_text=False,
            temperature=0.0,
        )
        segments = list(segments)
        text = " ".join(s.text.strip() for s in segments if s.text.strip())
        prob = float(info.language_probability or 0)
        score = min((s.avg_logprob for s in segments), default=-10.0)
        uncertain = not text or not math.isfinite(prob) or prob < 0.5 or score < -1.0
        return self.result(text, info.language or "unknown", prob, uncertain, started)

    @staticmethod
    def result(text, language, prob, uncertain, started):
        return {
            "text": text,
            "language": language,
            "confidence": prob,
            "uncertain": uncertain,
            "model": MODEL + "@" + REVISION,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        }
