"""Optional Sarvam speech adapters; server-only credentials, no recordings."""

import asyncio
import io
import json
import math
import time
import wave
from contextlib import suppress
from urllib.parse import urlencode

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from .recognition import RecognitionError, validated
from .synthesis import SynthesisUnavailable

MODEL = "saaras:v4"
VOICE_MODEL = "bulbul:v4-flash"
VOICE = {"ta": "gokul_ta_narration", "en": "simran_en_customer", "mix": "gokul_ta_narration"}
LANG = {"en": "en-IN", "ta": "ta-IN"}


def result(text, detected, prob, language, started):
    code = str(detected or LANG.get(language, "unknown")).split("-")[0]
    confidence = float(prob if prob is not None else 0.0)
    if not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise RecognitionError("Invalid language probability")
    mismatch = language in LANG and code not in (language, "unknown")
    # Language confidence is not word confidence; no automatic write based on it.
    return validated(
        {
            "text": str(text).strip(),
            "language": code,
            "confidence": confidence,
            "uncertain": not str(text).strip()
            or mismatch
            or (prob is not None and confidence < 0.5),
            "model": MODEL,
            "elapsed_ms": (time.perf_counter() - started) * 1000,
        }
    )


class SarvamSpeech:
    URL = "https://api.sarvam.ai/speech-to-text"
    WS_URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"

    def __init__(self, key, transport=None, connector=connect):
        self.key, self.transport, self.connector = key, transport, connector

    async def close(self):
        pass

    async def recognize(self, pcm, language=None):
        if not isinstance(pcm, bytes) or not 640 <= len(pcm) <= 384000 or len(pcm) % 2:
            raise RecognitionError("Invalid PCM utterance.")
        start = time.perf_counter()
        if not any(pcm):
            return result("", "unknown", 0, language, start)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(pcm)
        form = {
            "model": MODEL,
            "mode": "codemix" if language is None else "transcribe",
            "language_code": LANG.get(language, "unknown"),
        }
        try:
            async with httpx.AsyncClient(
                timeout=15, transport=self.transport, follow_redirects=False
            ) as client:
                response = await client.post(
                    self.URL,
                    headers={"api-subscription-key": self.key},
                    data=form,
                    files={"file": ("utterance.wav", buf.getvalue(), "audio/wav")},
                )
                response.raise_for_status()
                data = response.json()
            return result(
                data["transcript"],
                data.get("language_code"),
                data.get("language_probability"),
                language,
                start,
            )
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            raise RecognitionError("Sarvam speech unavailable; use reviewed text.") from None

    def begin_stream(self, language, partial):
        return SarvamTurn(self.key, language, partial, self.connector)


class SarvamTurn:
    """One bounded, cancelable utterance stream; partials never reach booking tools."""

    def __init__(self, key, language, partial, connector):
        self.key, self.language, self.partial, self.connector = key, language, partial, connector
        self.queue = asyncio.Queue(maxsize=601)
        self.ended = False
        self.task = asyncio.create_task(self.run())

    def feed(self, pcm):
        if self.ended or len(pcm) != 640:
            raise RecognitionError("Invalid streaming frame.")
        try:
            self.queue.put_nowait(pcm)
        except asyncio.QueueFull:
            self.cancel()
            raise RecognitionError("Streaming queue full.") from None

    def cancel(self):
        self.ended = True
        if not self.task.done():
            self.task.cancel()
        else:
            with suppress(asyncio.CancelledError, RecognitionError):
                self.task.result()

    async def finish(self):
        if not self.ended:
            self.ended = True
            try:
                self.queue.put_nowait(None)
            except asyncio.QueueFull:
                self.cancel()
                raise RecognitionError("Streaming queue full.") from None
        return await self.task

    async def run(self):
        start = time.perf_counter()
        params = urlencode(
            {
                "language_code": LANG.get(self.language, "auto"),
                "model": MODEL,
                "stream_type": "fast",
                "mode": "codemix" if self.language is None else "transcribe",
                "endpointing": "manual",
                "encoding": "linear16",
                "sample_rate": "16000",
            }
        )

        async def sender(ws):
            await ws.send(json.dumps({"event": "speech_start"}))
            while True:
                pcm = await self.queue.get()
                if pcm is None:
                    break
                await ws.send(pcm)
            await ws.send(json.dumps({"event": "speech_end"}))
            await ws.send(json.dumps({"event": "end"}))

        try:
            async with asyncio.timeout(25):
                async with self.connector(
                    SarvamSpeech.WS_URL + "?" + params,
                    additional_headers={"Api-Subscription-Key": self.key},
                    open_timeout=8,
                    max_size=65536,
                ) as ws:
                    first = json.loads(await ws.recv())
                    if first.get("event") != "session.begin":
                        raise RecognitionError("Sarvam stream unavailable.")
                    sending = asyncio.create_task(sender(ws))
                    final = None
                    try:
                        async for raw in ws:
                            msg = json.loads(raw)
                            event = msg.get("event")
                            if event == "error":
                                raise RecognitionError("Sarvam stream unavailable.")
                            if event == "transcript.partial":
                                text = msg.get("text")
                                if isinstance(text, str):
                                    await self.partial(text[:240])
                            if event == "transcript.final":
                                if final is not None:
                                    raise RecognitionError(
                                        "Multiple final utterances; review text."
                                    )
                                final = result(
                                    msg.get("text", ""),
                                    msg.get("language"),
                                    msg.get("language_confidence"),
                                    self.language,
                                    start,
                                )
                            if event == "session.end":
                                break
                        await sending
                        if final is None:
                            raise RecognitionError("No final speech result.")
                        return final
                    finally:
                        if not sending.done():
                            sending.cancel()
                            with suppress(asyncio.CancelledError):
                                await sending
        except (OSError, TimeoutError, WebSocketException, ValueError, TypeError, KeyError):
            raise RecognitionError("Sarvam streaming unavailable; use reviewed text.") from None


class SarvamTTS:
    URL = "https://api.sarvam.ai/text-to-speech/stream"

    def __init__(self, key, transport=None):
        self.key, self.transport = key, transport

    async def frames(self, text, language):
        if language not in VOICE or not text or len(text) > 1000:
            raise SynthesisUnavailable("Invalid text")
        data = {
            "text": text,
            "language_code": "en-IN" if language == "en" else "ta-IN",
            "model": VOICE_MODEL,
            "speaker": VOICE[language],
            "speech_sample_rate": 24000,
            "output_audio_codec": "linear16",
            "pace": 1.0,
        }
        buffer = bytearray()
        total = 0
        try:
            async with httpx.AsyncClient(
                timeout=15, transport=self.transport, follow_redirects=False
            ) as client, client.stream(
                "POST", self.URL, headers={"api-subscription-key": self.key}, json=data
            ) as response:
                response.raise_for_status()
                if not response.headers.get("content-type", "").startswith("audio/pcm"):
                    raise SynthesisUnavailable("Unexpected audio format")
                async for chunk in response.aiter_bytes(chunk_size=960):
                    total += len(chunk)
                    if total > 24000 * 2 * 30:
                        raise SynthesisUnavailable("Speech length exceeded")
                    buffer.extend(chunk)
                    while len(buffer) >= 960:
                        yield bytes(buffer[:960])
                        del buffer[:960]
            if total == 0 or total % 2:
                raise SynthesisUnavailable("Empty or malformed audio")
            if buffer:
                yield bytes(buffer) + bytes(960 - len(buffer))
        except (httpx.HTTPError, ValueError, TypeError):
            raise SynthesisUnavailable("Sarvam voice unavailable.") from None
