import asyncio
import json
from contextlib import asynccontextmanager

import httpx
import pytest

from voxpilot.audio.sarvam import SarvamSpeech, SarvamTTS
from voxpilot.config import Settings


def test_sarvam_credential_and_consent_guard():
    with pytest.raises(ValueError):
        Settings(stt="sarvam", sarvam_key="fake")
    with pytest.raises(ValueError):
        Settings(tts="sarvam", sarvam_key="fake")
    assert (
        Settings(stt="sarvam", tts="sarvam", allow_external_audio=True, sarvam_key="fake").stt
        == "sarvam"
    )


def test_rest_transcript_uses_server_key_and_mode():
    def handler(req):
        assert req.headers["api-subscription-key"] == "fake"
        assert b"saaras:v4" in req.content and b"RIFF" in req.content
        return httpx.Response(
            200,
            json={
                "transcript": "\u0bb5\u0ba3\u0b95\u0bcd\u0b95\u0bae\u0bcd",
                "language_code": "ta-IN",
            },
        )

    adapter = SarvamSpeech("fake", transport=httpx.MockTransport(handler))
    t = asyncio.run(adapter.recognize(b"\x01\x01" * 320, "ta"))
    assert t.language == "ta" and t.text and not t.uncertain


def test_realtime_chunks_partials_and_final():
    sent = []
    partials = []

    class WS:
        def __init__(self):
            self.events = asyncio.Queue()

        async def recv(self):
            return json.dumps({"event": "session.begin"})

        async def send(self, msg):
            sent.append(msg)
            if isinstance(msg, bytes):
                if len([x for x in sent if isinstance(x, bytes)]) == 1:
                    self.events.put_nowait({"event": "transcript.partial", "text": "Friday"})
            elif json.loads(msg)["event"] == "speech_end":
                self.events.put_nowait({"event": "transcript.final", "text": "Friday 10 AM"})
            elif json.loads(msg)["event"] == "end":
                self.events.put_nowait({"event": "session.end", "audio_duration_s": 0.04})

        def __aiter__(self):
            return self

        async def __anext__(self):
            event = await self.events.get()
            return json.dumps(event)

    @asynccontextmanager
    async def connector(url, **kwargs):
        assert "endpointing=manual" in url and "language_code=en-IN" in url
        assert kwargs["additional_headers"]["Api-Subscription-Key"] == "fake"
        yield WS()

    async def go():
        async def partial(text):
            partials.append(text)

        speech = SarvamSpeech("fake", connector=connector)
        turn = speech.begin_stream("en", partial)
        turn.feed(bytes(640))
        turn.feed(bytes(640))
        return await turn.finish()

    result = asyncio.run(go())
    assert result.text == "Friday 10 AM"
    assert partials == ["Friday"]
    assert len([x for x in sent if isinstance(x, bytes)]) == 2


def test_streamed_tts_frames_and_no_header_override():
    def handler(req):
        data = json.loads(req.content)
        assert (
            data["model"] == "bulbul:v4-flash"
            and data["language_code"] == "ta-IN"
            and data["speech_sample_rate"] == 24000
        )
        return httpx.Response(
            200, headers={"content-type": "audio/pcm"}, content=bytes([1, 2]) * 700
        )

    async def go():
        return [
            frame
            async for frame in SarvamTTS("fake", transport=httpx.MockTransport(handler)).frames(
                "Tamil fictional reply", "ta"
            )
        ]

    frames = asyncio.run(go())
    assert len(frames) == 2 and all(len(f) == 960 for f in frames)
