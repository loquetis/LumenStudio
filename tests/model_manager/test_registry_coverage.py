from pathlib import Path

import pytest

from app.registry import ModelManagerError, detect_type, header_kind


def test_detect_helpers(tmp_path):
    assert detect_type(Path("/models/wan22.safetensors")) == "video"
    gguf = tmp_path / "plain.gguf"
    gguf.write_bytes(b"GGUF123")
    assert detect_type(gguf) == "image"
    other = tmp_path / "weights.bin"
    other.write_bytes(b"xxxx")
    assert detect_type(other) == "checkpoint"
    weird = tmp_path / "noext"
    weird.write_bytes(b"zzzz")
    assert detect_type(weird) == "unknown"
    missing = tmp_path / "gone.safetensors"
    assert header_kind(missing) is None


def test_more_registry_paths(manager, tmp_path):
    vox = tmp_path / "voxcpm2.safetensors"
    vox.write_bytes(b"abc")
    model = manager.register(vox, type="voice")
    assert model["vram_gb"] == 7.8
    manager.list_models(type_filter="voice")
    manager.list_models(type_filter="music")
    manager.list_models(type_filter="llm")
    with pytest.raises(ModelManagerError):
        manager.get(99999)
    missing_verify = manager.register(vox)
    Path(missing_verify["path"]).unlink()
    assert manager.verify(missing_verify["id"])["ok"] is False

    folder = tmp_path / "scan2"
    folder.mkdir()
    (folder / "keep.safetensors").write_bytes(b"keep")
    (folder / "skip.safetensors.part").write_bytes(b"nope")
    (folder / "notes.md").write_text("x")
    manager.scan([folder, tmp_path / "absent"])

    companion = tmp_path / "video_vae.safetensors"
    companion.write_bytes(b"vae")
    parent = tmp_path / "needs.safetensors"
    parent.write_bytes(b"parent")
    c = manager.register(companion, type="vae")
    p = manager.register(parent)
    manager.db.execute("UPDATE models SET companions = ? WHERE id = ?", ('["video_vae"]', p["id"]))
    deps = manager.dependents(c["id"])
    assert deps

    man = tmp_path / "models_manifest.json"
    man.write_text('{"models": [{"path": "missing.bin", "sha256": "00"}]}', encoding="utf-8")
    results = manager.verify_manifest(man)
    assert results[0]["ok"] is False
    with pytest.raises(ModelManagerError):
        manager.verify_manifest(tmp_path / "nope.json")

    not_dir = tmp_path / "file-not-dir"
    not_dir.write_text("x")
    with pytest.raises(ModelManagerError):
        manager.add_storage_folder(not_dir)

    again = tmp_path / "move-me.safetensors"
    again.write_bytes(b"zzz")
    moved = manager.register(again)
    Path(moved["path"]).unlink()
    with pytest.raises(ModelManagerError):
        manager.move(moved["id"], tmp_path / "dest")
