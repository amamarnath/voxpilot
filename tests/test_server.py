import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from voxpilot.desk import Desk
from voxpilot.server import server_for


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.server = server_for(Desk(Path(directory.name) / "test.sqlite"))
        cls.port = cls.server.server_port
        worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join, 5)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            defaults = {
                "Origin": f"http://127.0.0.1:{self.port}",
                "Content-Type": "application/json",
            }
            data = json.dumps(body) if body is not None else None
            connection.request("GET" if body is None else "POST", path, data, defaults | headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_health(self):
        status, body = self.request("/health")
        self.assertEqual((status, json.loads(body)["mode"]), (200, "simulation"))

    def test_assets_and_private_paths(self):
        for path in ("/", "/app.css", "/app.mjs", "/voice.mjs"):
            status, body = self.request(path)
            self.assertEqual(status, 200)
            self.assertTrue(body)
        for path in ("/.env", "/../README.md", "/missing"):
            self.assertEqual(self.request(path)[0], 404)

    def test_wrong_origin(self):
        self.assertEqual(self.request("/demo/calls", {}, Origin="https://example.com")[0], 403)

    def test_invalid_contract(self):
        self.assertEqual(self.request("/demo/turns", {"text": "confirm"})[0], 422)
        self.assertEqual(self.request("/demo/turns", {"text": "x" * 5000})[0], 413)

    def test_proposal_confirm_retry_and_stale_turn(self):
        status, body = self.request("/demo/calls", {})
        self.assertEqual(status, 201)
        data = {
            "call_id": json.loads(body)["call_id"],
            "event_id": "one",
            "version": 0,
            "text": "Friday 10am",
        }
        self.assertEqual(self.request("/demo/turns", data)[0], 200)
        data.update(event_id="two", version=1, text="சரி")
        first = self.request("/demo/turns", data)
        self.assertEqual(json.loads(first[1])["booking"], "fri10")
        self.assertEqual(first, self.request("/demo/turns", data))
        data.update(event_id="three")
        self.assertEqual(self.request("/demo/turns", data)[0], 409)
