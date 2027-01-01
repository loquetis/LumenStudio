"""ComfyUI HTTP + websocket client."""

from __future__ import annotations

import json
import uuid
from typing import Any, Callable
from urllib.parse import urlparse

import httpx


class ComfyError(RuntimeError):
    pass


class ComfyClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8188", timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.client_id = str(uuid.uuid4())

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def system_stats(self) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(self._url("/system_stats"))
            response.raise_for_status()
            return response.json()

    def object_info(self, node: str | None = None) -> dict[str, Any]:
        path = f"/object_info/{node}" if node else "/object_info"
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(self._url(path))
            response.raise_for_status()
            return response.json()

    def queue(self) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(self._url("/queue"))
            response.raise_for_status()
            return response.json()

    def history(self, prompt_id: str | None = None) -> dict[str, Any]:
        path = f"/history/{prompt_id}" if prompt_id else "/history"
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(self._url(path))
            response.raise_for_status()
            return response.json()

    def submit(self, workflow: dict[str, Any]) -> str:
        payload = {"prompt": workflow, "client_id": self.client_id}
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(self._url("/prompt"), json=payload)
            if response.status_code >= 400:
                raise ComfyError(response.text)
            data = response.json()
            if data.get("error"):
                raise ComfyError(str(data["error"]))
            prompt_id = data.get("prompt_id")
            if not prompt_id:
                raise ComfyError("ComfyUI did not return a prompt_id")
            return str(prompt_id)

    def interrupt(self) -> None:
        with httpx.Client(timeout=self.timeout) as client:
            client.post(self._url("/interrupt"))

    def free(self) -> None:
        with httpx.Client(timeout=self.timeout) as client:
            try:
                client.post(self._url("/free"), json={"unload_models": True, "free_memory": True})
            except httpx.HTTPError:
                pass

    def reachable(self) -> bool:
        try:
            self.system_stats()
            return True
        except Exception:
            return False

    def wait(
        self,
        prompt_id: str,
        timeout: float = 600.0,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        import threading
        import time

        stop = threading.Event()

        def pump() -> None:
            while not stop.is_set():
                self.listen_progress(
                    lambda message: on_progress({"prompt_id": prompt_id, "ws": message}) if on_progress else None,
                    timeout=0.2,
                )
                stop.wait(0.05)

        listener = None
        if on_progress:
            listener = threading.Thread(target=pump, daemon=True)
            listener.start()
        deadline = time.time() + timeout
        last = {}
        try:
            while time.time() < deadline:
                if cancel_check and cancel_check():
                    self.interrupt()
                    raise ComfyError("cancelled")
                hist = self.history(prompt_id)
                entry = hist.get(prompt_id) or hist
                if isinstance(entry, dict) and (entry.get("outputs") or entry.get("status", {}).get("completed")):
                    return entry
                status = (entry or {}).get("status") if isinstance(entry, dict) else None
                if isinstance(status, dict) and status.get("status_str") == "error":
                    raise ComfyError(str(status))
                if on_progress:
                    on_progress({"prompt_id": prompt_id, "history": entry})
                time.sleep(0.15)
                last = entry if isinstance(entry, dict) else {}
            raise ComfyError(f"Timed out waiting for {prompt_id}: {last}")
        finally:
            stop.set()

    def listen_progress(self, on_message: Callable[[dict[str, Any]], None], timeout: float = 0.2) -> None:
        try:
            import websocket  # type: ignore
        except Exception:
            websocket = None
        parsed = urlparse(self.base_url)
        ws_url = f"ws://{parsed.hostname}:{parsed.port or 80}/ws?clientId={self.client_id}"
        if websocket is None:
            try:
                from websockets.sync.client import connect

                with connect(ws_url, open_timeout=timeout) as ws:
                    raw = ws.recv(timeout=timeout)
                    if isinstance(raw, bytes):
                        return
                    on_message(json.loads(raw))
            except Exception:
                return
            return
        try:
            ws = websocket.create_connection(ws_url, timeout=timeout)
            raw = ws.recv()
            ws.close()
            if isinstance(raw, str):
                on_message(json.loads(raw))
        except Exception:
            return
