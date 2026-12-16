import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from chorekit_lite.cli import main


@pytest.fixture
def cli(capsys):
    """Run the CLI in-process and return (exit_code, stdout, stderr)."""
    def run(*args):
        code = main([str(a) for a in args])
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/ok":
            self._send(200, "<html><body>Welcome to the shop</body></html>", "text/html")
        elif self.path == "/health":
            self._send(200, json.dumps({"status": "ok", "db": {"connected": True}, "items": [1, 2]}))
        elif self.path == "/secure":
            if self.headers.get("Authorization") == "Bearer s3cret":
                self._send(200, json.dumps({"user": "me"}))
            else:
                self._send(401, json.dumps({"error": "unauthorized"}))
        elif self.path == "/down":
            self._send(503, "maintenance", "text/plain")
        else:
            self._send(404, "nope", "text/plain")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        self.server.posts.append(body)
        self._send(200, json.dumps({"received": True}))


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.posts = []
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()
