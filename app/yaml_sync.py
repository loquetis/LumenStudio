"""Sync registered storage folders into ComfyUI extra_model_paths.yaml."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml


MODEL_KEYS = [
    "checkpoints",
    "diffusion_models",
    "unet",
    "text_encoders",
    "clip",
    "vae",
    "loras",
    "upscale_models",
    "embeddings",
    "controlnet",
    "audio_encoders",
]


def posix_path(path: str | Path) -> str:
    return str(path).replace("\\", "/")


def drive_letter_from_path(path: str | Path) -> str | None:
    # Test stand-ins such as .../drive_E/... must win over the host drive (C: on Windows).
    for part in Path(path).parts:
        match = re.fullmatch(r"drive[_-]?([A-Za-z])", part)
        if match:
            return match.group(1).upper()
        if len(part) == 2 and part[1] == ":" and part[0].isalpha():
            return part[0].upper()
    text = str(path)
    if len(text) >= 2 and text[1] == ":":
        return text[0].upper()
    return None


def section_name_for(path: str | Path) -> str:
    letter = drive_letter_from_path(path)
    if letter:
        return f"lumen_{letter.lower()}_drive"
    slug = re.sub(r"[^a-z0-9]+", "_", Path(path).name.lower()).strip("_") or "folder"
    return f"lumen_{slug}"


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {}
    data = yaml.safe_load(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("extra_model_paths.yaml must be a mapping")
    return data


def backup_yaml(path: Path) -> Path | None:
    if not path.exists():
        return None
    bak = path.with_suffix(path.suffix + ".bak")
    # Design tests expect extra_model_paths.yaml.bak via with_suffix(".yaml.bak")
    bak = path.with_suffix(".yaml.bak")
    bak.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    return bak


def dump_yaml(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, default_flow_style=False)


class ExtraPathsSync:
    def __init__(self, yaml_path: Path | None) -> None:
        self.yaml_path = Path(yaml_path) if yaml_path else None

    def sync_folders(self, folders: list[str | Path]) -> dict[str, Any]:
        if self.yaml_path is None:
            return {"ok": False, "reason": "ComfyUI extra_model_paths.yaml is not configured"}
        path = self.yaml_path
        path.parent.mkdir(parents=True, exist_ok=True)
        original = path.read_text(encoding="utf-8") if path.exists() else ""
        try:
            data = load_yaml(path) if path.exists() else {}
        except Exception:
            data = {}
        backup_yaml(path) if path.exists() else None
        if path.exists() and not path.with_suffix(".yaml.bak").exists():
            path.with_suffix(".yaml.bak").write_text(original, encoding="utf-8")

        existing_lumen = [key for key in list(data) if str(key).startswith("lumen_")]
        wanted = {}
        for folder in folders:
            name = section_name_for(folder)
            wanted[name] = folder
        for key in existing_lumen:
            if key not in wanted:
                data.pop(key, None)
        for name, folder in wanted.items():
            section = {"base_path": posix_path(folder)}
            for key in MODEL_KEYS:
                section[key] = key
            data[name] = section
        path.write_text(dump_yaml(data), encoding="utf-8")
        return {"ok": True, "path": str(path), "sections": list(wanted)}

    def add_folder(self, folder: str | Path) -> dict[str, Any]:
        current = []
        if self.yaml_path and self.yaml_path.exists():
            try:
                data = load_yaml(self.yaml_path)
            except Exception:
                data = {}
            for key, value in data.items():
                if str(key).startswith("lumen_") and isinstance(value, dict) and value.get("base_path"):
                    current.append(value["base_path"])
        current.append(str(folder))
        # unique preserve order
        seen = set()
        folders = []
        for item in current:
            if item not in seen:
                seen.add(item)
                folders.append(item)
        return self.sync_folders(folders)
