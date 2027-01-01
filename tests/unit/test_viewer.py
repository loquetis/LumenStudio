"""Viewer endpoint security, Range requests and thumbnails."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.media import write_png, write_wav
from app.studio import Studio
from app.viewer import AssetAccessError, ensure_thumbnail, resolve_registered


def _studio_with_asset(tmp_path: Path, name: str, writer) -> tuple[Studio, Path]:
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    path = studio.output_dir / name
    writer(path)
    studio.db.execute(
        """INSERT INTO assets(project_id, job_id, kind, path, prompt, model, seed, settings, created_at, tags)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (None, None, "image", str(path), "cube", "flux2-klein", 1, "{}", 1.0, "[]"),
    )
    return studio, path


def test_registered_media_and_range(tmp_path):
    studio, path = _studio_with_asset(tmp_path, "clip.bin", lambda p: p.write_bytes(b"abcdefghij"))
    client = TestClient(create_app(studio))
    full = client.get("/api/media", params={"path": str(path)})
    assert full.status_code == 200
    assert full.content == b"abcdefghij"
    partial = client.get("/api/media", params={"path": str(path)}, headers={"Range": "bytes=2-5"})
    assert partial.status_code == 206
    assert partial.content == b"cdef"
    assert partial.headers["content-range"].startswith("bytes 2-5/")
    studio.stop()


def test_unregistered_and_traversal_are_rejected(tmp_path):
    studio, path = _studio_with_asset(tmp_path, "ok.png", lambda p: write_png(p, 64, 64, "ok", 1))
    secret = studio.output_dir / "secret.txt"
    secret.write_text("nope", encoding="utf-8")
    client = TestClient(create_app(studio))
    assert client.get("/api/media", params={"path": str(secret)}).status_code == 404
    assert client.get("/api/media", params={"path": "/etc/passwd"}).status_code == 404
    traversal = str(path.parent / ".." / "outputs" / "ok.png")
    assert client.get("/api/media", params={"path": traversal}).status_code == 400
    try:
        resolve_registered(str(path) + "/../secret.txt", {str(path)})
        raised = False
    except AssetAccessError as exc:
        raised = exc.status == 400
    assert raised
    studio.stop()


def test_text_open_and_delete_registered_asset(tmp_path, monkeypatch):
    studio, path = _studio_with_asset(tmp_path, "notes.txt", lambda p: p.write_text("hello viewer\n", encoding="utf-8"))
    opened = []
    monkeypatch.setattr("app.viewer.open_with_default", lambda target: opened.append(str(target)))
    monkeypatch.setattr("app.viewer.show_in_folder", lambda target: opened.append(str(target.parent)))
    client = TestClient(create_app(studio))
    text = client.get("/api/assets/text", params={"path": str(path)}).json()
    assert "hello viewer" in text["text"]
    assert client.post("/api/assets/open", json={"path": str(path), "mode": "open"}).json()["ok"]
    assert client.post("/api/assets/open", json={"path": str(path), "mode": "folder"}).json()["mode"] == "folder"
    asset_id = studio.db.query_one("SELECT id FROM assets WHERE path = ?", (str(path),))["id"]
    assert client.post("/api/assets/delete", json={"id": asset_id}).json()["ok"]
    assert client.get("/api/media", params={"path": str(path)}).status_code == 404
    assert opened
    studio.stop()


def test_thumbnail_generation_for_image_audio_and_video(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    image = studio.output_dir / "still.png"
    audio = studio.output_dir / "take.wav"
    video = studio.output_dir / "clip.mp4"
    write_png(image, 320, 180, "still", 2)
    write_wav(audio, seconds=0.4)
    studio.ffmpeg.write_color_mp4(video, seconds=0.4, width=160, height=90)
    cache = tmp_path / "thumbs"
    for source in (image, audio, video):
        thumb = ensure_thumbnail(source, cache, studio.ffmpeg)
        assert thumb.is_file() and thumb.stat().st_size > 20
    studio.stop()
