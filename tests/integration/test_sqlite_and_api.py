from fastapi.testclient import TestClient

from app.api import create_app
from app.db import Database
from app.studio import Studio
from app.version import __version__


def test_migrations(tmp_path):
    db = Database(tmp_path / "a.sqlite")
    db.set_setting("theme", "dark")
    db.close()
    db2 = Database(tmp_path / "a.sqlite")
    assert db2.get_setting("theme") == "dark"


def test_api_health_and_generate(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    studio.start()
    client = TestClient(create_app(studio))
    health = client.get("/api/health").json()
    assert health["version"] == __version__
    about = client.get("/api/about").json()
    assert about["version"] == "2.0.1"
    job = client.post("/api/generate/image", json={"prompt": "a red cube", "model": "flux2-klein", "width": 512, "height": 512, "steps": 4, "count": 1}).json()
    assert job["id"]
    result = studio.wait(job, timeout=20)
    assert result["status"] == "done"
    lib = client.get("/api/library").json()
    assert lib["assets"]
    logs = client.get("/api/logs").json()
    assert logs["lines"]
    studio.stop()


def test_settings_roundtrip(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    client = TestClient(create_app(studio))
    client.put("/api/settings", json={"values": {"comfyui_url": "http://127.0.0.1:8188", "user_name": "Corey"}})
    data = client.get("/api/settings").json()
    assert data["user_name"] == "Corey"
    studio.stop()
