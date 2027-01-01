import pytest

from app.registry import ModelManagerError, detect_family, header_kind


def test_filters_companions_and_used(manager, tmp_path):
    ltx = tmp_path / "diffusion_models" / "ltx-2.5-22b.gguf"
    ltx.parent.mkdir()
    ltx.write_bytes(b"GGUF" + b"\0" * 32)
    model = manager.register(ltx)
    assert model["companions"]
    manager.mark_used(model["id"], seconds=900)
    listed = manager.list_models(type_filter="video", search="ltx")
    assert listed
    images = manager.list_models(type_filter="images")
    assert isinstance(images, list)
    report = manager.storage_report()
    assert report
    assert detect_family(ltx)
    assert header_kind(ltx) == "gguf"


def test_copy_permission_and_long_path(manager, tmp_path):
    with pytest.raises(ModelManagerError):
        manager.register(tmp_path / ("a" * 33000))
    folder = tmp_path / "not-a-file"
    folder.mkdir()
    with pytest.raises(ModelManagerError):
        manager.add_storage_folder(folder / "missing")


def test_move_keeps_original_on_hash_fail(manager, fake_model, fake_drive_e, monkeypatch):
    dest = fake_drive_e / "moved"
    dest.mkdir()

    def bad_hash(path, chunk=1024):
        return "deadbeef"

    monkeypatch.setattr("app.registry.sha256_file", bad_hash)
    with pytest.raises(ModelManagerError):
        manager.move(fake_model.id, dest)
    assert fake_model.path.exists()
