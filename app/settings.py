"""Configurable paths and application settings. Nothing is hard-coded as the only option."""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from app.db import Database


def default_data_dir() -> Path:
    env = os.environ.get("LUMEN_DATA_DIR")
    if env:
        return Path(env)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "LumenStudio"
    return Path.home() / ".lumen-studio"


DEFAULTS: dict[str, Any] = {
    "theme": "dark",
    "comfyui_url": "http://127.0.0.1:8188",
    "comfyui_root": "",
    "comfyui_python": "",
    "extra_model_paths": "",
    "lmstudio_url": "http://127.0.0.1:1235",
    "lmstudio_model": "gemma-4-e4b",
    "ffmpeg_path": "ffmpeg",
    "ffprobe_path": "ffprobe",
    "blender_path": "",
    "f5_tts_venv": "",
    "f5_tts_script": "",
    "voxcpm2_venv": "",
    "voxcpm2_script": "",
    "qwen3_tts_venv": "",
    "qwen3_tts_script": "",
    "whisper_venv": "",
    "whisper_script": "",
    "whisper_model": "small",
    "output_dir": "",
    "projects_dir": "",
    "managed_models_dir": "",
    "storage_folders": [],
    "keep_warm": True,
    "idle_unload_minutes": 15,
    "low_vram": False,
    "notifications": True,
    "output_image_format": "png",
    "output_audio_format": "wav",
    "output_video_format": "mp4",
    "loudness_lufs": -14,
    "normalize_audio": True,
    "true_peak_dbtp": -1.0,
    "nvidia_smi": "nvidia-smi",
    "mock_engines": False,
    "demo_mode": False,
    "user_name": "Corey",
    "advanced_open": {},
    "voice_ref": "current",
    "voice_ref_wav": "",
    "voice_ref_txt": "",
}


# Suggested locations from CUBE-ALIEN. Used only as placeholders / first-run hints.
SUGGESTED_PATHS: dict[str, str] = {
    "comfyui_root": r"C:\Users\corey\workspace\ComfyUI_windows_portable",
    "storage_d_models": r"D:\AI\Models",
    "f5_tts_venv": r"C:\Users\corey\workspace\voice-clone",
    "voxcpm2_venv": r"C:\Users\corey\workspace\voxcpm2-tts",
    "qwen3_tts_venv": r"C:\Users\corey\workspace\qwen3-tts",
    "whisper_venv": r"C:\Users\corey\workspace\buildtools\whisper-venv",
    "lmstudio_models": r"D:\LM Studio Models",
}


class SettingsStore:
    def __init__(self, db: Database, data_dir: Path | None = None) -> None:
        self.db = db
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_defaults()

    def _ensure_defaults(self) -> None:
        current = self.db.all_settings()
        defaults = deepcopy(DEFAULTS)
        defaults["output_dir"] = str(self.data_dir / "outputs")
        defaults["projects_dir"] = str(self.data_dir / "projects")
        defaults["managed_models_dir"] = str(self.data_dir / "models")
        for key, value in defaults.items():
            if key not in current:
                self.db.set_setting(key, value)
        Path(self.get("output_dir")).mkdir(parents=True, exist_ok=True)
        Path(self.get("projects_dir")).mkdir(parents=True, exist_ok=True)

    def get(self, key: str, default: Any = None) -> Any:
        if default is None and key in DEFAULTS:
            default = DEFAULTS[key]
        return self.db.get_setting(key, default)

    def set(self, key: str, value: Any) -> None:
        self.db.set_setting(key, value)

    def update(self, values: dict[str, Any]) -> dict[str, Any]:
        for key, value in values.items():
            if key in DEFAULTS or key in {"output_dir", "projects_dir", "managed_models_dir"}:
                self.set(key, value)
        return self.as_dict()

    def as_dict(self) -> dict[str, Any]:
        data = deepcopy(DEFAULTS)
        data.update(self.db.all_settings())
        data["data_dir"] = str(self.data_dir)
        data["suggested_paths"] = SUGGESTED_PATHS
        return data

    def extra_model_paths_file(self) -> Path | None:
        explicit = self.get("extra_model_paths") or ""
        if explicit:
            return Path(explicit)
        root = self.get("comfyui_root") or ""
        if root:
            candidate = Path(root) / "extra_model_paths.yaml"
            nested = Path(root) / "ComfyUI" / "extra_model_paths.yaml"
            if nested.exists() or (Path(root) / "ComfyUI").exists():
                return nested
            return candidate
        return None
