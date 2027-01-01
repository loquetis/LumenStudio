from pathlib import Path

from app.registry import detect_type, sha256_file


def test_register_and_persist(manager, tmp_path):
    path = tmp_path / "loras" / "style.safetensors"
    path.parent.mkdir()
    path.write_bytes(b"abc123")
    model = manager.register(path)
    assert model["sha256"] == sha256_file(path)
    assert model["type"] == "lora"
    listed = manager.list_models()
    assert any(m["id"] == model["id"] for m in listed)


def test_scan_finds_new_and_missing(manager, tmp_path):
    folder = tmp_path / "scan"
    folder.mkdir()
    (folder / "a.gguf").write_bytes(b"GGUF" + b"\0" * 8)
    manager.add_storage_folder(folder)
    result = manager.scan()
    assert result["added"] >= 1
    model = manager.list_models()[0]
    Path(model["path"]).unlink()
    again = manager.scan()
    assert again["missing"] >= 1


def test_detect_type_from_folder():
    assert detect_type(Path("/x/loras/foo.safetensors")) == "lora"
    assert detect_type(Path("/x/upscale_models/RealESRGAN_x4plus.pth")) == "upscale"


def test_duplicate_path_updates(manager, tmp_path):
    path = tmp_path / "checkpoints" / "m.ckpt"
    path.parent.mkdir()
    path.write_bytes(b"one")
    a = manager.register(path)
    path.write_bytes(b"two-two")
    b = manager.register(path)
    assert a["id"] == b["id"]
    assert b["size_bytes"] == 7
