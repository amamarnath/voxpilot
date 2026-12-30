"""Loopback-only M0 UI for one developer. Do not expose this server to a network."""

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .desk import Conflict, UnknownCall

STATIC = Path(__file__).parent / "web"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.mjs": ("app.mjs", "text/javascript"),
    "/voice.mjs": ("voice.mjs", "text/javascript"),
}


def server_for(desk, port=0):
    class Handler(BaseHTTPRequestHandler):
        timeout = 6

        def log_message(self, *args):
            pass  # The simulator does not need path or transcript logs.

        @property
        def host(self):
            return "127.0.0.1:" + str(self.server.server_port)

        def respond(self, status, data, mime="application/json"):
            if not isinstance(data, bytes):
                data = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") != self.host:
                return self.respond(403, {"error": "Use the printed loopback address."})
            if self.path == "/health":
                return self.respond(200, {"status": "ok", "mode": "simulation"})
            if self.path not in ASSETS:
                return self.respond(404, {"error": "Unknown route."})
            filename, mime = ASSETS[self.path]
            self.respond(200, (STATIC / filename).read_bytes(), mime)

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                # Drain bounded request bodies before a short error response. Closing
                # a Windows socket with unread bytes can discard the response.
                raw = self.rfile.read(min(max(size, 0), 65536))
                if (
                    self.headers.get("Host") != self.host
                    or self.headers.get("Origin") != "http://" + self.host
                ):
                    return self.respond(403, {"error": "Use this page in its original tab."})
                if self.headers.get_content_type() != "application/json":
                    return self.respond(415, {"error": "Send JSON."})
                if not 0 < size <= 4096:
                    return self.respond(413, {"error": "Invalid request size."})
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    raise TypeError
                if self.path == "/demo/calls" and not data:
                    return self.respond(201, desk.create())
                if self.path == "/demo/turns":
                    if set(data) != {"call_id", "event_id", "version", "text"}:
                        raise ValueError
                    result = desk.send(**data)
                    return self.respond(200, result)
                self.respond(404, {"error": "Unknown route."})
            except (ValueError, TypeError, RecursionError):
                self.respond(422, {"error": "Invalid turn. Use a short phrase."})
            except Conflict as exc:
                self.respond(409, {"error": str(exc)})
            except UnknownCall:
                self.respond(404, {"error": "Call expired. Start a new demo."})
            except sqlite3.Error:
                self.respond(503, {"error": "Booking store unavailable. Retry the same turn."})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
