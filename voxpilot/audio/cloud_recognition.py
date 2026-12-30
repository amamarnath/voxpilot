"""Opt-in cloud ASR for low-memory laptops; no local recording."""

import asyncio
import io
import math
import time
import wave

import httpx

from .recognition import RecognitionError, validated


class GroqSpeech:
    URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(self, key, model="whisper-large-v3", transport=None):
        self.key, self.model, self.transport = key, model, transport
        self.lock = asyncio.Lock()

    async def close(self):
        pass

    async def recognize(self, pcm, language=None):
        if not isinstance(pcm, bytes) or not 640 <= len(pcm) <= 384000 or len(pcm) % 2:
            raise RecognitionError("Invalid PCM utterance.")
        started = time.perf_counter()
        if not any(pcm):
            return validated(
                {
                    "text": "",
                    "language": "unknown",
                    "confidence": 0.0,
                    "uncertain": True,
                    "model": self.model,
                    "elapsed_ms": 0.0,
                }
            )
        out = io.BytesIO()
        with wave.open(out, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(pcm)
        data = {"model": self.model, "temperature": "0", "response_format": "verbose_json"}
        if language in ("en", "ta"):
            data["language"] = language
        try:
            async with (
                self.lock,
                httpx.AsyncClient(
                    timeout=15, transport=self.transport, follow_redirects=False
                ) as client,
            ):
                r = await client.post(
                    self.URL,
                    headers={"Authorization": f"Bearer {self.key}"},
                    data=data,
                    files={"file": ("utterance.wav", out.getvalue(), "audio/wav")},
                )
                r.raise_for_status()
                value = r.json()
            text = value["text"].strip()
            segments = value.get("segments", [])
            low = min((float(x["avg_logprob"]) for x in segments), default=-10.0)
            silence = max((float(x.get("no_speech_prob", 0.0)) for x in segments), default=1.0)
            if not math.isfinite(low) or not math.isfinite(silence):
                raise ValueError("Invalid metadata")
            # A conservative heuristic, not a calibrated confidence probability.
            confidence = math.exp(min(0.0, low))
            detected = str(value.get("language", "unknown")).casefold()
            detected = {"english": "en", "tamil": "ta"}.get(detected, detected)
            mismatch = language in ("en", "ta") and detected not in (language, "unknown")
            return validated(
                {
                    "text": text,
                    "language": detected,
                    "confidence": confidence,
                    "uncertain": not text or low < -1 or silence > 0.6 or mismatch,
                    "model": self.model,
                    "elapsed_ms": (time.perf_counter() - started) * 1000,
                }
            )
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
            raise RecognitionError("External speech recognition unavailable; use text.") from None
