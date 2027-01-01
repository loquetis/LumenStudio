import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from app.engines.lmstudio import LMStudioClient


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_GET(self):
        body = json.dumps({"data": [{"id": "gemma-4-e4b"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        body = json.dumps({"choices": [{"message": {"content": "a red fox in snow"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_lmstudio_fake_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    client = LMStudioClient(url)
    assert client.reachable()
    assert client.models()[0]["id"] == "gemma-4-e4b"
    assert "fox" in client.complete("fox")
    client.unload()
    server.shutdown()
