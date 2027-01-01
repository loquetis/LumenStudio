"""Fake ComfyUI server for integration tests. No GPU required."""

from __future__ import annotations

import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse


_NODE_NAMES = [
    "CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage",
    "UpscaleModelLoader", "LoadImage", "ImageUpscaleWithModel", "UNETLoader", "CLIPLoader", "VAELoader",
    "ConditioningZeroOut", "CFGGuider", "KSamplerSelect", "Flux2Scheduler", "EmptyFlux2LatentImage",
    "RandomNoise", "SamplerCustomAdvanced", "ModelSamplingAuraFlow", "EmptySD3LatentImage",
    "UnetLoaderGGUF", "DualCLIPLoader", "FluxGuidance", "ModelSamplingSD3", "Wan22ImageToVideoLatent",
    "LTXVImgToVideo", "LTXVConditioning", "LTXVPreprocess", "EmptyLTXVLatentVideo", "LTXVImgToVideoInplace",
    "LTXVEmptyLatentAudio", "LTXVConcatAVLatent", "LTXVDualCFGGuider", "ManualSigmas", "LTXVSeparateAVLatent",
    "LatentUpscaleModelLoader", "LTXVLatentUpsampler", "VAEDecodeTiled", "LTXVAudioVAEDecode", "SaveAudio",
    "TextEncodeAceStepAudio1.5", "EmptyAceStep1.5LatentAudio", "VAEDecodeAudio", "ConditioningStableAudio",
    "EmptyLatentAudio", "LoadFramePackModel", "FramePackSampler",
]
OBJECT_INFO = {name: {"input": {"required": {}}} for name in _NODE_NAMES}


class FakeComfyState:
    def __init__(self) -> None:
        self.prompts: dict[str, dict[str, Any]] = {}
        self.queue: list[str] = []
        self.fail_next = False
        self.interrupted = False
        self.progress: list[dict[str, Any]] = []


STATE = FakeComfyState()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/system_stats":
            self._json({"system": {"os": "fake"}, "devices": [{"name": "FakeGPU", "vram_total": 8192}]})
            return
        if path == "/object_info" or path.startswith("/object_info/"):
            node = path.split("/")[-1] if path.count("/") == 2 else None
            if node and node != "object_info":
                self._json({node: OBJECT_INFO.get(node, {})})
            else:
                self._json(OBJECT_INFO)
            return
        if path == "/queue":
            self._json({"queue_running": [], "queue_pending": STATE.queue})
            return
        if path == "/history" or path.startswith("/history/"):
            prompt_id = path.split("/")[-1] if path.count("/") == 2 else None
            if prompt_id and prompt_id != "history":
                self._json({prompt_id: STATE.prompts.get(prompt_id, {})})
            else:
                self._json(STATE.prompts)
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            pass
        if path == "/prompt":
            if STATE.fail_next:
                STATE.fail_next = False
                self._json({"error": "fake failure"}, 400)
                return
            prompt_id = str(uuid.uuid4())
            STATE.queue.append(prompt_id)
            STATE.prompts[prompt_id] = {"status": {"status_str": "running"}, "outputs": {}}

            def finish() -> None:
                time.sleep(0.05)
                if STATE.interrupted:
                    STATE.prompts[prompt_id] = {"status": {"status_str": "error", "completed": False}, "outputs": {}}
                    return
                STATE.prompts[prompt_id] = {
                    "status": {"status_str": "success", "completed": True},
                    "outputs": {"7": {"images": [{"filename": f"{prompt_id}.png", "subfolder": "", "type": "output"}]}},
                }
                out_dir = __import__("os").environ.get("LUMEN_FAKE_COMFY_OUT")
                if out_dir:
                    path = __import__("pathlib").Path(out_dir)
                    path.mkdir(parents=True, exist_ok=True)
                    try:
                        from PIL import Image

                        Image.new("RGB", (320, 180), (180, 40, 40)).save(path / f"{prompt_id}.png")
                    except Exception:
                        (path / f"{prompt_id}.png").write_bytes(b"fakepng")
                if prompt_id in STATE.queue:
                    STATE.queue.remove(prompt_id)

            threading.Thread(target=finish, daemon=True).start()
            self._json({"prompt_id": prompt_id, "number": 1})
            return
        if path == "/interrupt":
            STATE.interrupted = True
            self._json({"ok": True})
            return
        if path == "/free":
            self._json({"ok": True})
            return
        self._json({"error": "not found"}, 404)


def start_fake_comfy(host: str = "127.0.0.1", port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    STATE.prompts.clear()
    STATE.queue.clear()
    STATE.fail_next = False
    STATE.interrupted = False
    server = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    bound = server.server_address[1]
    return server, f"http://{host}:{bound}"
