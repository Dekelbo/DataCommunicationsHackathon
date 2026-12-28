"""A fake Overseer for testing on our own computer (the real one is only in the lab).

Run it with:  python tests/mock_overseer.py
It listens on 127.0.0.1:8000, thinks for a few seconds and picks the longer petition.
"""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MOCK_HOST = "127.0.0.1"
MOCK_PORT = 8000
THINKING_SECONDS = 3


class MockHandler(BaseHTTPRequestHandler):
    """Answers one POST request in the way the test asked for."""

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length))
        self.server.requests.append(request)

        # The tests can script how each request is answered
        behavior = self.server.behaviors.pop(0) if self.server.behaviors else "ok"
        time.sleep(self.server.thinking_seconds)
        try:
            self.answer(behavior, request["petitions"])
        except OSError:
            pass    # the client gave up and closed the connection

    def answer(self, behavior, petitions):
        if behavior == "ok":
            winner = 0 if len(petitions[0]["text"]) >= len(petitions[1]["text"]) else 1
            self.send_json(200, {"winner": winner,
                                 "rationale": f"Petition {winner} said more."})
        elif behavior == "rate_limit":
            self.send_json(429, {"error": "too many requests"}, {"Retry-After": "1"})
        elif behavior == "server_error":
            self.send_json(500, {"error": "the Overseer crashed"})
        elif behavior == "bad_request":
            self.send_json(400, {"error": "bad request"})
        elif behavior == "bad_json":
            self.send_raw(200, b"not json")
        elif behavior == "bad_winner":
            self.send_json(200, {"winner": 7, "rationale": "?"})
        elif behavior == "slow":
            time.sleep(2)
            self.send_json(200, {"winner": 0, "rationale": "late"})
        # "drop": send nothing, so the connection is just closed

    def send_json(self, status, body, headers=None):
        self.send_raw(status, json.dumps(body).encode(), headers)

    def send_raw(self, status, data, headers=None):
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass    # keep the test output clean


def create_mock(port=MOCK_PORT, behaviors=(), thinking_seconds=0):
    """Create the server. Port 0 lets the operating system pick a free port."""
    server = ThreadingHTTPServer((MOCK_HOST, port), MockHandler)
    server.daemon_threads = True
    server.behaviors = list(behaviors)
    server.thinking_seconds = thinking_seconds
    server.requests = []
    return server


if __name__ == "__main__":
    print(f"Mock Overseer on http://{MOCK_HOST}:{MOCK_PORT}, Ctrl+C to stop")
    try:
        create_mock(thinking_seconds=THINKING_SECONDS).serve_forever()
    except KeyboardInterrupt:
        print("Stopped")
