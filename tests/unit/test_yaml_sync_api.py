from fastapi.testclient import TestClient

from app.api import create_app
from app.studio import Studio


def test_yaml_sync_endpoint(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    client = TestClient(create_app(studio))
    response = client.post("/api/models/yaml-sync")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    studio.stop()
