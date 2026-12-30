import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new
from tests.test_socket import HELLO, socket
from voxpilot.api.app import create_app
from voxpilot.audio.cloud_recognition import GroqSpeech
from voxpilot.audio.protocol import INPUT, Frame
from voxpilot.config import Settings


def test_external_audio_separate_permission():
    with pytest.raises(ValueError):
        Settings(stt="groq", llm_key="synthetic")
    Settings(stt="groq", llm_key="synthetic", allow_external_audio=True)


def test_cloud_transcript_mock_only():
    calls = []

    def handler(req):
        calls.append(req)
        assert str(req.url) == GroqSpeech.URL
        assert b"RIFF" in req.content and b"whisper-large-v3" in req.content
        return httpx.Response(
            200,
            json={
                "text": "Friday 10 AM",
                "language": "en",
                "segments": [{"avg_logprob": -0.15, "no_speech_prob": 0.02}],
            },
        )

    adapter = GroqSpeech("fake-key", transport=httpx.MockTransport(handler))
    result = asyncio.run(adapter.recognize(b"\x01\x01" * 320))
    assert result.text == "Friday 10 AM" and not result.uncertain
    quiet = asyncio.run(adapter.recognize(bytes(640)))
    assert quiet.uncertain and len(calls) == 1


def test_websocket_cloud_audio_rejects_before_consent():
    app = create_app(Settings(stt="groq", llm_key="synthetic", allow_external_audio=True))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        call = new(client).json()["call_id"]
        with socket(client, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            hello = ws.receive_json()
            assert hello["speech_mode"] == "groq"
            data = Frame(INPUT, hello["input_epoch"], 0, bytes(640)).pack()
            ws.send_bytes(data)
            assert ws.receive_json()["code"] == "EXTERNAL_AUDIO_CONSENT_REQUIRED"
            ws.send_json({"type": "audio.consent", "accepted": True})
            assert ws.receive_json()["accepted"]
            ws.send_bytes(data)
            assert ws.receive_json()["type"] == "frame.ack"
            ws.send_json({"type": "audio.consent", "accepted": False})
            assert not ws.receive_json()["accepted"]


def test_cloud_language_mismatch_requires_review():
    def handler(_req):
        return httpx.Response(
            200,
            json={
                "text": "yes",
                "language": "english",
                "segments": [{"avg_logprob": -0.1, "no_speech_prob": 0.01}],
            },
        )

    adapter = GroqSpeech("fake-key", transport=httpx.MockTransport(handler))
    result = asyncio.run(adapter.recognize(b"\x01\x01" * 320, language="ta"))
    assert result.language == "en" and result.uncertain
