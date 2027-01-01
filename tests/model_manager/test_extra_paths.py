
import yaml


def test_adding_folder_on_other_drive_writes_section(manager, fake_drive_e, comfy_yaml):
    before = comfy_yaml.read_text()
    (fake_drive_e / "AI/Models").mkdir(parents=True)
    manager.add_storage_folder(fake_drive_e / "AI/Models")
    data = yaml.safe_load(comfy_yaml.read_text())
    assert data["lumen_e_drive"]["base_path"] == str(fake_drive_e / "AI/Models").replace("\\", "/")
    assert "videostudio_d_models" in data  # existing section untouched
    assert comfy_yaml.with_suffix(".yaml.bak").read_text() == before


def test_unlink_keeps_file_delete_uses_recycle_bin(manager, fake_model, recycle_bin):
    manager.unlink(fake_model.id)
    assert fake_model.path.exists()
    manager.register(fake_model.path)
    manager.delete(fake_model.id, confirm=True)
    assert recycle_bin.contains(fake_model.path)


def test_remove_only_lumen_sections(manager, fake_drive_e, fake_drive_d, comfy_yaml):
    (fake_drive_e / "AI/Models").mkdir(parents=True)
    (fake_drive_d / "AI/Models").mkdir(parents=True)
    manager.add_storage_folder(fake_drive_e / "AI/Models")
    manager.add_storage_folder(fake_drive_d / "AI/Models")
    manager.remove_storage_folder(fake_drive_e / "AI/Models")
    data = yaml.safe_load(comfy_yaml.read_text())
    assert "lumen_e_drive" not in data
    assert "lumen_d_drive" in data
    assert "videostudio_d_models" in data
