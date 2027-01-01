"""LM Studio OpenAI-compatible API client."""

from __future__ import annotations

from typing import Any

import httpx


class LMStudioClient:
    def __init__(self, base_url: str = "http://127.0.0.1:1235", timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def models(self) -> list[dict[str, Any]]:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(f"{self.base_url}/v1/models")
            response.raise_for_status()
            data = response.json()
            return list(data.get("data") or [])

    def reachable(self) -> bool:
        try:
            self.models()
            return True
        except Exception:
            return False

    def complete(self, prompt: str, model: str = "gemma-4-e4b", system: str | None = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {"model": model, "messages": messages, "temperature": 0.7}
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(f"{self.base_url}/v1/chat/completions", json=payload)
            if response.status_code == 400:
                self._load_configured_model(model)
                response = client.post(f"{self.base_url}/v1/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    def _load_configured_model(self, model: str) -> None:
        from app.proc import run as proc_run

        proc_run(["lms", "load", model, "-y"], timeout=120, capture_output=True, text=True)

    def unload(self, model: str | None = None) -> None:
        with httpx.Client(timeout=10.0) as client:
            try:
                client.post(f"{self.base_url}/api/v1/models/unload", json={"model": model} if model else {})
            except httpx.HTTPError:
                try:
                    client.post(f"{self.base_url}/v1/models/unload", json={})
                except httpx.HTTPError:
                    pass
