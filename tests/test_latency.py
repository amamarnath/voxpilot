def test_reply_first_and_flush_metrics_are_epoch_scoped():
    from fastapi.testclient import TestClient

    from tests.test_api import ORIGIN, new
    from tests.test_socket import HELLO, socket
    from voxpilot.api.app import create_app

    app = create_app()
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        call = new(client).json()["call_id"]
        client.post(
            f"/v1/calls/{call}/turns", json={"event_id": "p", "version": 0, "text": "Friday 10 AM"}
        )
        with socket(client, f"/v1/calls/{call}/audio") as ws:
            ws.send_json(HELLO)
            ws.receive_json()
            ws.send_json({"type": "reply.read"})
            reply = ws.receive_json()
            for epoch in (
                reply["playback_epoch"] + 100,
                reply["playback_epoch"],
                reply["playback_epoch"],
            ):
                ws.send_json({"type": "reply.first", "epoch": epoch, "version": reply["version"]})
            ws.send_json({"type": "reply.cancel"})
            cancelled = ws.receive_json()
            ws.send_json({"type": "reply.flushed", "epoch": cancelled["playback_epoch"]})
            ws.send_json({"type": "reply.flushed", "epoch": cancelled["playback_epoch"]})
            ws.send_json({"type": "stream.end"})
            assert ws.receive_json()["type"] == "stream.summary"
        stats = app.state.telemetry.latency_summary()
        assert stats["reply_playback"]["samples"] == 1
        assert stats["cancel_flush"]["samples"] == 1
        assert stats["reply_playback"]["p95_ms"] >= 0
