from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.demo import seed_demo
from app.studio import Studio


def test_full_api_surface(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    studio.start()
    client = TestClient(create_app(studio))

    assert client.get("/api/dashboard").status_code == 200
    assert client.get("/api/gpu").json()["available"] is True
    est = client.post("/api/estimate", json={"kind": "image", "settings": {"model": "flux2-klein", "width": 1024, "height": 1024, "steps": 4}}).json()
    assert est["seconds"] > 0

    video = client.post("/api/generate/video", json={"model": "wan-2.2-ti2v-5b", "prompt": "clip", "frames": 17, "width": 832, "height": 480, "steps": 4}).json()
    music = client.post("/api/generate/music", json={"model": "ace-step-1.5-turbo", "length": 10, "takes": 1, "description": "beat"}).json()
    voice = client.post("/api/generate/voice", json={"engine": "f5-tts", "text": "hello", "length": 4}).json()
    up = client.post("/api/generate/upscale", json={"width": 64, "height": 64, "scale": 2}).json()
    tr = client.post("/api/generate/transcribe", json={"path": "x.wav"}).json()
    for job in (video, music, voice, up, tr):
        result = studio.wait(job, timeout=20)
        assert result["status"] == "done"

    assets = client.get("/api/library").json()["assets"]
    assert assets
    media = client.get("/api/media", params={"path": assets[0]["path"]})
    assert media.status_code == 200

    project = client.post("/api/projects", json={"name": "Shot list", "kind": "video"}).json()
    assert project["name"] == "Shot list"
    assert client.get("/api/projects").json()["projects"]

    helper = client.post("/api/assistant", json={"task": "prompt", "text": "fox"}).json()
    assert helper["text"]
    lyrics = client.post("/api/assistant", json={"task": "lyrics", "text": "rain"}).json()
    assert "[verse]" in lyrics["text"]

    jobs = client.get("/api/jobs").json()
    done_id = jobs["jobs"][0]["id"]
    client.post(f"/api/jobs/{done_id}/retry")
    client.post("/api/queue/pause")
    client.post("/api/queue/resume")
    client.post("/api/queue/reorder", json={"ids": [done_id]})
    client.post(f"/api/jobs/{done_id}/cancel")

    exported = client.get("/api/logs/export")
    assert exported.status_code == 200

    html = client.get("/")
    assert html.status_code == 404
    assert not Path("web").exists()
    studio.stop()


def test_model_api_and_demo(tmp_path):
    studio = Studio(data_dir=tmp_path / "demo", mock=True, demo=True)
    seed_demo(studio)
    client = TestClient(create_app(studio))
    models = client.get("/api/models").json()
    assert models["models"]
    model_id = models["models"][0]["id"]
    client.post(f"/api/models/{model_id}/verify")
    folder = tmp_path / "scanme"
    folder.mkdir()
    sample = folder / "new.safetensors"
    sample.write_bytes(b"abc")
    added = client.post("/api/models/add", json={"path": str(sample)}).json()
    assert added["id"]
    client.post("/api/models/storage", json={"path": str(folder)})
    client.post("/api/models/scan", json={})
    client.post(f"/api/models/{added['id']}/unlink")
    studio.stop()


def test_media_forbidden(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    client = TestClient(create_app(studio))
    response = client.get("/api/media", params={"path": "/etc/passwd"})
    assert response.status_code == 404
    studio.stop()
