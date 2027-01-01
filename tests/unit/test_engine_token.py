"""Launch-token protection for the headless engine API."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.studio import Studio


def test_api_requires_launch_token_when_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMEN_API_TOKEN", "launch-secret")
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    client = TestClient(create_app(studio))
    assert client.get("/api/health").status_code == 401
    ok = client.get("/api/health", headers={"X-Lumen-Token": "launch-secret"})
    assert ok.status_code == 200
    assert ok.json()["version"]
    query = client.get("/api/health", params={"token": "launch-secret"})
    assert query.status_code == 200
    studio.stop()


def test_html_ui_is_not_part_of_the_engine(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    client = TestClient(create_app(studio))
    assert client.get("/").status_code == 404
    assert not Path("web/index.html").exists()
    studio.stop()
