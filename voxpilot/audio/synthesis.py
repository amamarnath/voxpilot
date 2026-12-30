"""Optional local eSpeak PCM adapter. Never use a remote fallback."""

import io
import os
import shutil
import struct
import subprocess
import wave
from pathlib import Path


class SynthesisUnavailable(Exception):
    pass


def wav_to_pcm(wav, target=24000):
    with wave.open(io.BytesIO(wav), "rb") as src:
        if src.getsampwidth() != 2 or src.getnchannels() not in (1, 2):
            raise SynthesisUnavailable("Unsupported speech format.")
        rate = src.getframerate()
        count = src.getnframes()
        if not rate or not count:
            raise SynthesisUnavailable("Invalid speech output.")
        channels = src.getnchannels()
        # Streaming WAV writers may declare an unknown length. Bound actual PCM.
        frames = src.readframes(min(count, rate * 30 + 1))
        if not frames or len(frames) > rate * 30 * channels * 2 or len(frames) % (channels * 2):
            raise SynthesisUnavailable("Invalid or excessive speech output.")
    values = struct.unpack("<" + "h" * (len(frames) // 2), frames)
    if channels == 2:
        values = tuple((a + b) // 2 for a, b in zip(values[::2], values[1::2]))
    # Linear interpolation for eSpeak's usual 22.05kHz to 24kHz output.
    if rate > target:
        raise SynthesisUnavailable("Unsupported downsample source; choose a supported local voice.")
    result = []
    for i in range(round(len(values) * target / rate)):
        at = i * rate / target
        j = min(int(at), len(values) - 1)
        k = min(j + 1, len(values) - 1)
        result.append(round(values[j] + (values[k] - values[j]) * (at - j)))
    return struct.pack("<" + "h" * len(result), *result)


class Espeak:
    def __init__(self, executable=None):
        local = (
            Path(__file__).resolve().parents[2] / "var" / "tools" / "espeak-1.52.0" / "extracted"
        )
        portable = next(local.rglob("espeak-ng.exe"), None) if local.is_dir() else None
        self.executable = (
            executable or shutil.which("espeak-ng") or (str(portable) if portable else None)
        )
        self.env = os.environ.copy()
        if portable and self.executable == str(portable):
            self.env["ESPEAK_DATA_PATH"] = str(portable.parent / "espeak-ng-data")

    def synthesize(self, text, language):
        if not self.executable:
            raise SynthesisUnavailable("eSpeak NG not installed.")
        if (
            language not in ("en", "ta", "mix")
            or not isinstance(text, str)
            or not 0 < len(text) <= 1000
        ):
            raise SynthesisUnavailable("Unsupported language or text.")
        voice = "ta" if language == "ta" else "en"
        try:
            info = subprocess.run(
                [self.executable, "--voices", voice],
                capture_output=True,
                timeout=5,
                check=True,
                env=self.env,
            )
            if len(info.stdout.splitlines()) < 2:
                raise SynthesisUnavailable("Local voice unavailable.")
            result = subprocess.run(
                [self.executable, "-v", voice, "-b", "1", "--stdout", "--stdin"],
                input=text.encode("utf-8"),
                capture_output=True,
                timeout=10,
                check=True,
                env=self.env,
            )
            return wav_to_pcm(result.stdout)
        except (OSError, subprocess.SubprocessError, wave.Error, EOFError):
            raise SynthesisUnavailable("Local speech generation unavailable.") from None
