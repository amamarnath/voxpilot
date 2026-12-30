import io
import struct
import wave

import pytest

from voxpilot.audio.protocol import OUTPUT, Frame
from voxpilot.audio.speaker import frames
from voxpilot.audio.synthesis import Espeak, SynthesisUnavailable, wav_to_pcm


def fake_wav():
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(16000)
        file.writeframes(struct.pack("<320h", *([200] * 320)))
    return out.getvalue()


def test_wav_conversion_and_frame():
    pcm = wav_to_pcm(fake_wav())
    assert len(pcm) == 960
    (f,) = frames(pcm, 9)
    assert Frame.unpack(f.pack(), OUTPUT).epoch == 9
    assert Frame.unpack(f.pack(), OUTPUT).payload == pcm


def test_missing_voice_is_explicit():
    with pytest.raises(SynthesisUnavailable):
        Espeak(executable="voxpilot-nonexistent-voice-executable").synthesize("hello", "en")
