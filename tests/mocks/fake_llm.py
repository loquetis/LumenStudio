"""Tiny LM Studio stand-in for Topic to Video tests."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


PLAN = {
    "title": "Red cubes in rain",
    "description": "A short film about red cubes.",
    "tags": ["cubes", "rain", "lumen"],
    "narration": (
        "A red cube waits in the rain beside the quiet street. "
        "Water beads on its painted faces and the pavement shines. "
        "Then the cube begins to glow with a warm steady light. "
        "The glow spreads across the wet stones until the whole corner feels awake."
    ),
    "music_prompt": "soft piano and rain",
    "sections": [
        {
            "id": "s01",
            "heading": "Rain",
            "text": "A red cube waits in the rain beside the quiet street. Water beads on its painted faces and the pavement shines.",
            "visual_prompt": "a red cube on wet pavement, cinematic light",
            "duration": 2.0,
            "on_screen_text": "Rain",
            "motion_prompt": "slow push in",
            "shot_type": "still",
        },
        {
            "id": "s02",
            "heading": "Glow",
            "text": "Then the cube begins to glow with a warm steady light. The glow spreads across the wet stones until the whole corner feels awake.",
            "visual_prompt": "the same red cube glowing softly",
            "duration": 2.0,
            "on_screen_text": "Glow",
            "motion_prompt": "slow pull back",
            "shot_type": "still",
        },
    ],
}


class Handler(BaseHTTPRequestHandler):
    replies: list[str] = []

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/v1/models"):
            self._json({"data": [{"id": "gemma-4-e4b"}]})
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        if self.path.startswith("/v1/chat/completions"):
            content = self.replies.pop(0) if self.replies else json.dumps(PLAN)
            self._json({"choices": [{"message": {"content": content}}]})
            return
        if "unload" in self.path:
            self._json({"ok": True})
            return
        self._json({"error": "not found"}, 404)


def start_fake_llm(host: str = "127.0.0.1", port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    Handler.replies = []
    server = ThreadingHTTPServer((host, port), Handler)
    import threading

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    bound = server.server_address[1]
    return server, f"http://{host}:{bound}"
