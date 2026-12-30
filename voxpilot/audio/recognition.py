"""Bounded local ASR adapter. Transcripts are provisional candidates, never writes."""

import asyncio
import base64
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str
    confidence: float
    uncertain: bool
    model: str
    elapsed_ms: float


class RecognitionError(Exception):
    pass


def validated(value):
    try:
        if not isinstance(value, dict) or value.get("error"):
            raise ValueError
        t = Transcript(**value)
        if (
            not isinstance(t.text, str)
            or len(t.text) > 2000
            or not isinstance(t.language, str)
            or type(t.uncertain) is not bool
            or not isinstance(t.model, str)
            or type(t.confidence) not in (float, int)
            or not math.isfinite(t.confidence)
            or not 0 <= t.confidence <= 1
            or type(t.elapsed_ms) not in (float, int)
            or not math.isfinite(t.elapsed_ms)
            or t.elapsed_ms < 0
        ):
            raise ValueError
        return t
    except (ValueError, TypeError):
        raise RecognitionError("Invalid worker response.") from None


class WorkerClient:
    def __init__(self, root=ROOT, timeout=35):
        self.root = Path(root)
        self.timeout = timeout
        self.proc = None
        self.lock = asyncio.Lock()

    async def _read(self):
        line = await asyncio.wait_for(self.proc.stdout.readline(), self.timeout)
        if not line:
            raise RecognitionError("Worker stopped.")
        try:
            return json.loads(line)
        except ValueError:
            raise RecognitionError("Invalid worker response.") from None

    async def _start(self):
        if self.proc and self.proc.returncode is None:
            return
        py = (
            self.root
            / "speech"
            / ".venv"
            / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        )
        if not py.is_file():
            raise RecognitionError("Local speech environment unavailable.")
        self.proc = await asyncio.create_subprocess_exec(
            str(py),
            "-u",
            str(self.root / "speech" / "worker.py"),
            "--serve",
            cwd=str(self.root),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            limit=65536,
        )
        ready = await self._read()
        if ready.get("ready") is not True:
            raise RecognitionError("Local model unavailable.")

    async def _stop(self):
        proc, self.proc = self.proc, None
        if proc and proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()

    async def close(self):
        await self._stop()

    async def recognize(self, pcm, language=None):
        if not isinstance(pcm, bytes) or not 640 <= len(pcm) <= 384000 or len(pcm) % 2:
            raise RecognitionError("Invalid PCM utterance.")
        async with self.lock:
            try:
                await self._start()
                payload = json.dumps({"pcm": base64.b64encode(pcm).decode(), "language": language})
                self.proc.stdin.write((payload + "\n").encode())
                await asyncio.wait_for(self.proc.stdin.drain(), self.timeout)
                return validated(await self._read())
            except asyncio.CancelledError:
                await self._stop()
                raise
            except (TimeoutError, RecognitionError, OSError, ValueError, NotImplementedError):
                await self._stop()
                raise RecognitionError("Local speech recognition unavailable; use text.") from None
