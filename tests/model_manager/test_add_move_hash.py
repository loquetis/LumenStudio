from pathlib import Path

import pytest

from app.registry import ModelManagerError, sha256_file


def test_add_in_place_copy_and_move(manager, tmp_path, fake_drive_d):
    src_dir = tmp_path / "inbox"
    src_dir.mkdir()
    src = src_dir / "model.safetensors"
    src.write_bytes(b"weights-123")
    in_place = manager.register(src)
    assert Path(in_place["path"]) == src
    managed = fake_drive_d / "managed"
    copied = manager.register(src, copy_to=managed)
    assert Path(copied["path"]).exists()
    assert src.exists()
    moved_src = src_dir / "moved.safetensors"
    moved_src.write_bytes(b"move-me")
    moved = manager.register(moved_src, copy_to=managed, move=True)
    assert Path(moved["path"]).exists()
    assert not moved_src.exists()


def test_bad_paths(manager, tmp_path):
    with pytest.raises(ModelManagerError):
        manager.register(tmp_path / "missing.safetensors")
    junk = tmp_path / "notes.txt"
    junk.write_text("hello")
    with pytest.raises(ModelManagerError):
        manager.register(junk)
    partial = tmp_path / "model.safetensors.part"
    partial.write_bytes(b"xx")
    with pytest.raises(ModelManagerError):
        manager.register(partial)
    with pytest.raises(ModelManagerError):
        manager.add_storage_folder(tmp_path / "no-such-folder")


def test_hash_and_corrupt(manager, tmp_path):
    path = tmp_path / "checkpoints" / "a.ckpt"
    path.parent.mkdir()
    path.write_bytes(b"good-bytes")
    model = manager.register(path)
    assert manager.verify(model["id"])["ok"] is True
    path.write_bytes(b"truncated")
    result = manager.verify(model["id"], expected=model["sha256"])
    assert result["ok"] is False


def test_manifest_verify(manager, tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    target = folder / "ace.safetensors"
    target.write_bytes(b"ace-bytes")
    digest = sha256_file(target)
    manifest = folder / "models_manifest.json"
    manifest.write_text('{"files": {"ace.safetensors": "%s"}}' % digest, encoding="utf-8")
    results = manager.verify_manifest(manifest)
    assert results[0]["ok"] is True


def test_move_between_drives(manager, fake_model, fake_drive_e):
    dest = fake_drive_e / "AI" / "Models"
    dest.mkdir(parents=True)
    moved = manager.move(fake_model.id, dest)
    assert Path(moved["path"]).exists()
    assert not fake_model.path.exists()
    assert moved["sha256"]


def test_delete_requires_confirm(manager, fake_model):
    with pytest.raises(ModelManagerError):
        manager.delete(fake_model.id, confirm=False)
    assert fake_model.path.exists()


def test_unc_missing(manager):
    with pytest.raises(ModelManagerError):
        manager.register(r"\\server\share\missing.safetensors")
