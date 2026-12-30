import pytest
from fastapi.testclient import TestClient

from tests.test_api import ORIGIN, new
from tests.test_socket import HELLO, socket
from voxpilot.api.app import create_app
from voxpilot.audio.synthesis import SynthesisUnavailable
from voxpilot.config import Settings


@pytest.mark.parametrize("fail", [False, True])
def test_sarvam_reply_does_not_silently_downgrade(fail):
    class FakeTTS:
        count = 0

        async def frames(self, text, language):
            self.count += 1
            if fail:
                raise SynthesisUnavailable("mock provider failure")
            yield bytes([1, 2]) * 480

    app = create_app(
        Settings(
            profile="local",
            stt="sarvam",
            tts="sarvam",
            allow_external_audio=True,
            sarvam_key="fake",
        )
    )
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        fake = FakeTTS()
        app.state.streaming_tts = fake
        mode = c.get("/v1/site-mode").json()
        assert mode["voice_mode"] == "sarvam" and mode["external_audio"]
        call = new(c).json()["call_id"]
        with socket(c, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            assert ws.receive_json()["voice_mode"] == "sarvam"
            ws.send_json({"type": "reply.read"})
            assert ws.receive_json()["code"] == "VOICE_CONSENT_REQUIRED"
            assert fake.count == 0
            ws.send_json({"type": "audio.consent", "accepted": True})
            assert ws.receive_json()["accepted"]
            ws.send_json({"type": "reply.read"})
            reply = ws.receive_json()
            assert fake.count == 1
            if fail:
                assert reply["code"] == "STREAM_TTS_UNAVAILABLE"
            else:
                assert reply["provider"] == "sarvam" and reply["mode"] == "pcm"
                assert len(ws.receive_bytes()) == 972
                assert ws.receive_json()["type"] == "reply.end"
