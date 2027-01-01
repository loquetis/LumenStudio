"""Model registry and Model Manager: add, scan, hash, move, unlink, delete."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.db import Database
from app.recycle import RecycleBin
from app.yaml_sync import ExtraPathsSync, drive_letter_from_path


MODEL_EXTENSIONS = {".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin", ".onnx", ".sft"}
SKIP_NAMES = {".ds_store", "thumbs.db", "models_manifest.json"}

FOLDER_TYPES = {
    "checkpoints": "checkpoint",
    "diffusion_models": "diffusion",
    "unet": "unet",
    "loras": "lora",
    "lora": "lora",
    "vae": "vae",
    "text_encoders": "text_encoder",
    "clip": "text_encoder",
    "upscale_models": "upscale",
    "embeddings": "embedding",
    "controlnet": "controlnet",
    "audio_encoders": "audio_encoder",
}

KIND_HINTS = [
    ("lora", "lora"),
    ("vae", "vae"),
    ("upscale", "upscale"),
    ("esrgan", "upscale"),
    ("whisper", "whisper"),
    ("ace-step", "music"),
    ("ace_step", "music"),
    ("stable-audio", "music"),
    ("stable_audio", "music"),
    ("f5-tts", "voice"),
    ("voxcpm", "voice"),
    ("qwen3-tts", "voice"),
    ("framepack", "video"),
    ("wan", "video"),
    ("ltx", "video"),
    ("flux", "image"),
    ("z-image", "image"),
    ("zimage", "image"),
    ("juggernaut", "image"),
    ("pony", "image"),
    ("gguf", "image"),
]


KNOWN_COMPANIONS = {
    "ltx-2.5": ["gemma encoder", "video vae", "audio vae", "x2 upscaler"],
    "ltx-2.5-22b": ["gemma encoder", "video vae", "audio vae", "x2 upscaler"],
    "flux2-klein": ["vae", "text encoder"],
    "wan-2.2": ["vae", "text encoder"],
}


class ModelManagerError(Exception):
    pass


@dataclass
class DetectedModel:
    path: Path
    name: str
    type: str
    family: str
    size_bytes: int


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def file_looks_incomplete(path: Path) -> bool:
    name = path.name.lower()
    return name.endswith(".part") or name.endswith(".tmp") or name.endswith(".crdownload")


def detect_type(path: Path) -> str:
    lowered = str(path).lower().replace("\\", "/")
    for folder, typ in FOLDER_TYPES.items():
        if f"/{folder}/" in f"/{lowered}/" or path.parent.name.lower() == folder:
            return typ
    name = path.name.lower()
    for hint in KIND_HINTS:
        if isinstance(hint, tuple):
            needle, typ = hint
        else:
            needle, typ = hint, "image"
        if needle in name or needle in lowered:
            return typ
    suffix = path.suffix.lower()
    if suffix == ".gguf":
        return "diffusion"
    if suffix in MODEL_EXTENSIONS:
        return "checkpoint"
    return "unknown"


def detect_family(path: Path) -> str:
    name = path.name.lower()
    for family in (
        "flux2-klein",
        "flux.2",
        "z-image",
        "juggernaut",
        "pony",
        "flux",
        "wan",
        "ltx",
        "framepack",
        "ace-step",
        "stable-audio",
        "f5",
        "voxcpm",
        "qwen3",
        "whisper",
        "realesrgan",
    ):
        if family.replace(".", "") in name.replace(".", "") or family in name:
            return family
    return path.suffix.lower().lstrip(".") or "unknown"


def header_kind(path: Path) -> str | None:
    try:
        with path.open("rb") as handle:
            magic = handle.read(16)
    except OSError:
        return None
    if magic.startswith(b"GGUF"):
        return "gguf"
    if magic.startswith(b"{") or path.suffix.lower() == ".safetensors":
        return "safetensors"
    return None


def drive_of(path: Path) -> str:
    letter = drive_letter_from_path(path)
    if letter:
        return f"{letter}:"
    if os.name == "nt":
        return path.drive or ""
    return path.anchor or "/"


class ModelRegistry:
    def __init__(
        self,
        db: Database,
        recycle: RecycleBin | None = None,
        yaml_sync: ExtraPathsSync | None = None,
        clock_time=None,
    ) -> None:
        self.db = db
        self.recycle = recycle or RecycleBin()
        self.yaml_sync = yaml_sync
        self._now = clock_time or time.time

    def add_storage_folder(self, folder: str | Path, label: str | None = None) -> dict[str, Any]:
        path = Path(folder)
        if not path.exists():
            raise ModelManagerError(f"Folder does not exist: {path}")
        if not path.is_dir():
            raise ModelManagerError(f"Not a folder: {path}")
        if not os.access(path, os.R_OK):
            raise ModelManagerError(f"Folder is not readable: {path}")
        existing = self.db.query_one("SELECT * FROM storage_folders WHERE path = ?", (str(path),))
        if not existing:
            self.db.execute(
                "INSERT INTO storage_folders(path, label, added_at) VALUES (?, ?, ?)",
                (str(path), label or path.name, self._now()),
            )
        if self.yaml_sync:
            folders = [row["path"] for row in self.list_storage_folders()]
            self.yaml_sync.sync_folders(folders)
        return self.db.query_one("SELECT * FROM storage_folders WHERE path = ?", (str(path),)) or {}

    def list_storage_folders(self) -> list[dict[str, Any]]:
        return self.db.query("SELECT * FROM storage_folders ORDER BY id")

    def remove_storage_folder(self, folder: str | Path) -> None:
        self.db.execute("DELETE FROM storage_folders WHERE path = ?", (str(folder),))
        if self.yaml_sync:
            folders = [row["path"] for row in self.list_storage_folders()]
            self.yaml_sync.sync_folders(folders)

    def register(
        self,
        path: str | Path,
        name: str | None = None,
        type: str | None = None,
        copy_to: str | Path | None = None,
        move: bool = False,
        compute_hash: bool = True,
    ) -> dict[str, Any]:
        src = Path(path)
        self._validate_path(src)
        dest = src
        if copy_to:
            dest_dir = Path(copy_to)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / src.name
            if move:
                shutil.move(str(src), str(dest))
            else:
                shutil.copy2(src, dest)
        detected_type = type or detect_type(dest)
        if detected_type == "unknown":
            detected_type = "checkpoint"
        digest = sha256_file(dest) if compute_hash and dest.is_file() else None
        size = dest.stat().st_size if dest.exists() else 0
        companions = self._companions_for(dest)
        existing = self.db.query_one("SELECT * FROM models WHERE path = ?", (str(dest),))
        payload = (
            name or dest.stem,
            detected_type,
            detect_family(dest),
            str(dest),
            size,
            digest,
            json.dumps(companions),
            self._vram_guess(detected_type, dest),
            self._now(),
            "ready",
            drive_of(dest),
        )
        if existing:
            self.db.execute(
                """UPDATE models SET name=?, type=?, family=?, size_bytes=?, sha256=?, companions=?,
                   vram_gb=?, status=?, drive=?, missing=0 WHERE id=?""",
                (
                    payload[0],
                    payload[1],
                    payload[2],
                    payload[4],
                    payload[5],
                    payload[6],
                    payload[7],
                    payload[9],
                    payload[10],
                    existing["id"],
                ),
            )
            model_id = existing["id"]
        else:
            cur = self.db.execute(
                """INSERT INTO models(name, type, family, path, size_bytes, sha256, companions, vram_gb,
                   added_at, status, drive) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                payload,
            )
            model_id = cur.lastrowid
        return self.get(model_id)

    def _validate_path(self, path: Path) -> None:
        text = str(path)
        if text.startswith("\\\\") or text.startswith("//"):
            # UNC is allowed if reachable, but missing UNC should fail clearly.
            if not path.exists():
                raise ModelManagerError(f"UNC path is not reachable: {path}")
        if len(text) > 32000:
            raise ModelManagerError("Path is too long.")
        if not path.exists():
            raise ModelManagerError(f"File does not exist: {path}")
        if path.is_file() and file_looks_incomplete(path):
            raise ModelManagerError(f"File is still being copied: {path}")
        if path.is_file() and path.suffix.lower() not in MODEL_EXTENSIONS and header_kind(path) is None:
            raise ModelManagerError(f"Not a model file: {path}")
        if path.is_file() and not os.access(path, os.R_OK):
            raise ModelManagerError(f"File is not readable: {path}")

    def _companions_for(self, path: Path) -> list[str]:
        name = path.name.lower()
        for key, companions in KNOWN_COMPANIONS.items():
            if key.replace(".", "") in name.replace(".", "") or key in name:
                return companions
        return []

    def _vram_guess(self, typ: str, path: Path) -> float:
        name = path.name.lower()
        if "ltx-2.5" in name or "ltx_2.5" in name:
            return 8.0
        if "voxcpm" in name:
            return 7.8
        if typ in {"lora", "vae", "upscale"}:
            return 0.5
        if typ in {"voice", "whisper"}:
            return 2.0
        size_gb = path.stat().st_size / (1024**3) if path.exists() and path.is_file() else 4.0
        return round(min(8.0, max(2.0, size_gb * 0.7 + 1.5)), 1)

    def get(self, model_id: int) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM models WHERE id = ?", (model_id,))
        if not row:
            raise ModelManagerError(f"Unknown model id {model_id}")
        return self._decorate(row)

    def list_models(self, type_filter: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT * FROM models WHERE status IS NULL OR status != 'unlinked' ORDER BY name")
        out = [self._decorate(r) for r in rows]
        if type_filter and type_filter != "all":
            mapping = {
                "images": {"checkpoint", "diffusion", "unet", "lora", "image"},
                "image": {"checkpoint", "diffusion", "unet", "lora", "image"},
                "video": {"video", "diffusion"},
                "music": {"music"},
                "voice": {"voice"},
                "llm": {"llm"},
            }
            allowed = mapping.get(type_filter.lower(), {type_filter.lower()})
            out = [m for m in out if m["type"] in allowed or m.get("kind") in allowed]
        if search:
            needle = search.lower()
            out = [m for m in out if needle in m["name"].lower() or needle in m["path"].lower()]
        return out

    def _decorate(self, row: dict[str, Any]) -> dict[str, Any]:
        data = dict(row)
        data["companions"] = json.loads(row.get("companions") or "[]")
        data["size_gb"] = round((row.get("size_bytes") or 0) / (1024**3), 2)
        data["missing"] = bool(row.get("missing")) or not Path(row["path"]).exists()
        data["status"] = "missing" if data["missing"] else (row.get("status") or "ready")
        data["kind"] = self._kind_from_type(row.get("type") or "", row.get("name") or "")
        return data

    def _kind_from_type(self, typ: str, name: str) -> str:
        lowered = f"{typ} {name}".lower()
        if typ in {"lora"}:
            return "lora"
        if typ in {"upscale"} or "esrgan" in lowered:
            return "upscale"
        if typ in {"music"} or "ace" in lowered or "stable-audio" in lowered:
            return "music"
        if typ in {"voice"} or "tts" in lowered:
            return "voice"
        if typ in {"video"} or any(k in lowered for k in ("wan", "ltx", "framepack")):
            return "video"
        if typ in {"whisper"}:
            return "whisper"
        return "image"

    def scan(self, folders: list[str | Path] | None = None) -> dict[str, Any]:
        roots = [Path(p) for p in (folders or [r["path"] for r in self.list_storage_folders()])]
        found = 0
        added = 0
        missing = 0
        for root in roots:
            if not root.exists():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                for filename in filenames:
                    path = Path(dirpath) / filename
                    if path.suffix.lower() not in MODEL_EXTENSIONS:
                        continue
                    if file_looks_incomplete(path):
                        continue
                    found += 1
                    existing = self.db.query_one("SELECT id FROM models WHERE path = ?", (str(path),))
                    if not existing:
                        try:
                            self.register(path)
                            added += 1
                        except ModelManagerError:
                            continue
        for model in self.db.query("SELECT id, path FROM models"):
            if not Path(model["path"]).exists():
                self.db.execute("UPDATE models SET missing = 1, status = ? WHERE id = ?", ("missing", model["id"]))
                missing += 1
            else:
                self.db.execute("UPDATE models SET missing = 0 WHERE id = ?", (model["id"],))
        return {"found": found, "added": added, "missing": missing}

    def unlink(self, model_id: int) -> dict[str, Any]:
        model = self.get(model_id)
        # Keep the row so a later register() of the same path restores the same id.
        self.db.execute("UPDATE models SET status = ? WHERE id = ?", ("unlinked", model_id))
        return {"ok": True, "unlinked": model["id"], "path": model["path"], "file_kept": Path(model["path"]).exists()}

    def dependents(self, model_id: int) -> list[dict[str, Any]]:
        model = self.get(model_id)
        name = Path(model["path"]).stem.lower()
        hits = []
        for other in self.list_models():
            if other["id"] == model_id:
                continue
            companions = " ".join(other.get("companions") or []).lower()
            if name and name in companions:
                hits.append(other)
        return hits

    def delete(self, model_id: int, confirm: bool = False) -> dict[str, Any]:
        if not confirm:
            raise ModelManagerError("Delete requires confirmation.")
        model = self.get(model_id)
        deps = self.dependents(model_id)
        path = Path(model["path"])
        if path.exists():
            self.recycle.send(path)
        self.db.execute("DELETE FROM models WHERE id = ?", (model_id,))
        return {"ok": True, "deleted": model_id, "path": str(path), "dependents": deps}

    def move(self, model_id: int, target_folder: str | Path) -> dict[str, Any]:
        model = self.get(model_id)
        src = Path(model["path"])
        if not src.exists():
            raise ModelManagerError(f"Source is missing: {src}")
        dest_dir = Path(target_folder)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        usage = shutil.disk_usage(dest_dir)
        if usage.free < src.stat().st_size + 1024:
            raise ModelManagerError("Target drive does not have enough free space.")
        tmp = dest.with_suffix(dest.suffix + ".partial")
        try:
            shutil.copy2(src, tmp)
            if model.get("sha256"):
                copied = sha256_file(tmp)
                if copied != model["sha256"]:
                    tmp.unlink(missing_ok=True)
                    raise ModelManagerError("Hash mismatch after copy; original kept.")
            tmp.replace(dest)
            src.unlink()
        except Exception:
            if tmp.exists():
                tmp.unlink()
            raise
        self.db.execute(
            "UPDATE models SET path = ?, drive = ? WHERE id = ?",
            (str(dest), drive_of(dest), model_id),
        )
        if self.yaml_sync:
            folders = [row["path"] for row in self.list_storage_folders()]
            if str(dest_dir) not in folders:
                try:
                    self.add_storage_folder(dest_dir)
                except ModelManagerError:
                    pass
        return self.get(model_id)

    def verify(self, model_id: int, expected: str | None = None) -> dict[str, Any]:
        model = self.get(model_id)
        path = Path(model["path"])
        if not path.exists():
            return {"ok": False, "reason": "missing", "id": model_id}
        digest = sha256_file(path)
        recorded = expected or model.get("sha256")
        ok = recorded is None or recorded == digest
        if not ok:
            self.db.execute("UPDATE models SET status = ? WHERE id = ?", ("corrupt", model_id))
        else:
            self.db.execute("UPDATE models SET sha256 = ?, status = ? WHERE id = ?", (digest, "ready", model_id))
        return {"ok": ok, "sha256": digest, "expected": recorded, "id": model_id}

    def verify_manifest(self, manifest_path: str | Path) -> list[dict[str, Any]]:
        path = Path(manifest_path)
        if not path.exists():
            raise ModelManagerError(f"Manifest not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        results = []
        entries = data.get("files") or data.get("models") or data
        if isinstance(entries, dict):
            items = entries.items()
        else:
            items = []
            for entry in entries:
                if isinstance(entry, dict):
                    items.append((entry.get("path") or entry.get("file"), entry.get("sha256") or entry.get("hash")))
        for rel, expected in items:
            file_path = Path(rel)
            if not file_path.is_absolute():
                file_path = path.parent / rel
            if not file_path.exists():
                results.append({"path": str(file_path), "ok": False, "reason": "missing"})
                continue
            digest = sha256_file(file_path)
            results.append({"path": str(file_path), "ok": digest == expected, "sha256": digest, "expected": expected})
        return results

    def mark_used(self, model_id: int, seconds: float | None = None) -> None:
        model = self.get(model_id)
        avg = model.get("avg_seconds")
        if seconds:
            avg = seconds if not avg else (float(avg) * 0.7 + float(seconds) * 0.3)
        self.db.execute(
            "UPDATE models SET last_used = ?, avg_seconds = ? WHERE id = ?",
            (self._now(), avg, model_id),
        )

    def storage_report(self) -> list[dict[str, Any]]:
        reports = []
        seen = set()
        candidates = [Path(r["path"]) for r in self.list_storage_folders()]
        if os.name == "nt":
            for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                root = Path(f"{letter}:/")
                if root.exists():
                    candidates.append(root)
        else:
            candidates.append(Path("/"))
        for path in candidates:
            try:
                usage = shutil.disk_usage(path if path.exists() else path.parent)
            except OSError:
                continue
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            reports.append(
                {
                    "path": str(path),
                    "drive": drive_of(path),
                    "free_gb": round(usage.free / (1024**3), 1),
                    "total_gb": round(usage.total / (1024**3), 1),
                }
            )
        return reports
