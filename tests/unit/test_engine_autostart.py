from app.engines.lmstudio import LMStudioClient
from app.studio import Studio


def test_comfy_job_auto_starts_when_unreachable(tmp_path, monkeypatch):
    studio = Studio(data_dir=tmp_path / "data", mock=False)
    studio.settings.set("mock_engines", False)
    studio.mock = False
    started = {"count": 0}

    monkeypatch.setattr(studio.comfy, "reachable", lambda: started["count"] > 0)
    monkeypatch.setattr(studio, "start_comfyui", lambda: started.__setitem__("count", started["count"] + 1) or {"ok": True})
    studio._ensure_engines("image")
    assert started["count"] == 1
    studio.stop()


def test_lmstudio_retries_after_http_400(monkeypatch):
    client = LMStudioClient("http://127.0.0.1:1235")
    calls = {"posts": 0, "loads": 0}

    class FakeResponse:
        def __init__(self, status, payload=None):
            self.status_code = status
            self._payload = payload or {}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, timeout=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            calls["posts"] += 1
            if calls["posts"] == 1:
                return FakeResponse(400)
            return FakeResponse(200, {"choices": [{"message": {"content": "loaded"}}]})

    monkeypatch.setattr("app.engines.lmstudio.httpx.Client", FakeClient)
    monkeypatch.setattr(client, "_load_configured_model", lambda model: calls.__setitem__("loads", calls["loads"] + 1))
    assert client.complete("hello", model="gemma-4-e4b") == "loaded"
    assert calls["loads"] == 1
    assert calls["posts"] == 2


def test_installer_desktop_shortcut_is_default_on():
    text = open("packaging/installer.iss", encoding="utf-8").read()
    assert 'Name: "desktopicon"' in text
    assert "Flags: unchecked" not in text
