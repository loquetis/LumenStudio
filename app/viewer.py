"""Safe asset access, thumbnails, and desktop open helpers."""

from __future__ import annotations

import hashlib
import os
import wave
from pathlib import Path
from typing import Any

from app.proc import popen as proc_popen

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIDEO_EXT = {".mp4", ".webm", ".mov", ".mkv"}
AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
TEXT_EXT = {".txt", ".srt", ".json", ".md", ".vtt"}


class AssetAccessError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def media_kind(path: str | Path, fallback: str = "file") -> str:
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in TEXT_EXT:
        return "text"
    return fallback or "file"


def reject_traversal(path: str) -> None:
    raw = Path(path)
    if not path or "\x00" in path:
        raise AssetAccessError(400, "Invalid path")
    if ".." in raw.parts or ".." in path.replace("\\", "/").split("/"):
        raise AssetAccessError(400, "Path traversal is not allowed")


def resolve_registered(path: str, registered: set[str]) -> Path:
    reject_traversal(path)
    try:
        resolved = Path(path).expanduser().resolve()
    except OSError as exc:
        raise AssetAccessError(400, "Invalid path") from exc
    allowed = set()
    for item in registered:
        try:
            allowed.add(str(Path(item).expanduser().resolve()))
        except OSError:
            continue
    if str(resolved) not in allowed:
        raise AssetAccessError(404, "Asset is not registered")
    if not resolved.is_file():
        raise AssetAccessError(404, "File not found")
    return resolved


def thumb_path(cache_dir: Path, source: Path) -> Path:
    digest = hashlib.sha256(str(source.resolve()).encode("utf-8")).hexdigest()[:20]
    return cache_dir / f"{digest}.png"


def write_waveform(source: Path, dest: Path, width: int = 640, height: int = 160) -> Path:
    from PIL import Image, ImageDraw

    dest.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (width, height), (18, 20, 30))
    draw = ImageDraw.Draw(image)
    samples: list[int] = []
    try:
        with wave.open(str(source), "rb") as handle:
            frames = handle.readframes(handle.getnframes())
            width_bytes = handle.getsampwidth()
            step = max(1, width_bytes)
            for i in range(0, len(frames), step * max(1, (len(frames) // step) // width or 1)):
                chunk = frames[i : i + step]
                if len(chunk) < step:
                    break
                samples.append(int.from_bytes(chunk[:2], "little", signed=True))
    except Exception:
        samples = []
    mid = height // 2
    if not samples:
        draw.line((0, mid, width, mid), fill=(124, 108, 240), width=2)
    else:
        peak = max(1, max(abs(value) for value in samples))
        for x, value in enumerate(samples[:width]):
            amp = int((abs(value) / peak) * (mid - 8))
            draw.line((x, mid - amp, x, mid + amp), fill=(124, 108, 240))
    image.save(dest, format="PNG")
    return dest


def ensure_thumbnail(source: Path, cache_dir: Path, ffmpeg: Any) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = thumb_path(cache_dir, source)
    if dest.is_file() and dest.stat().st_mtime >= source.stat().st_mtime:
        return dest
    kind = media_kind(source)
    if kind == "image":
        from PIL import Image

        image = Image.open(source).convert("RGB")
        image.thumbnail((640, 360))
        image.save(dest, format="PNG")
        return dest
    if kind == "video" and ffmpeg is not None and ffmpeg.available():
        ffmpeg.run(["-i", str(source), "-frames:v", "1", "-vf", "scale=640:-2", str(dest)])
        if dest.is_file():
            return dest
    if kind == "audio":
        if ffmpeg is not None and ffmpeg.available():
            try:
                ffmpeg.run(
                    [
                        "-i",
                        str(source),
                        "-filter_complex",
                        "showwavespic=s=640x160:colors=7c6cf0",
                        "-frames:v",
                        "1",
                        str(dest),
                    ]
                )
                if dest.is_file():
                    return dest
            except Exception:
                pass
        return write_waveform(source, dest)
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (640, 360), (18, 20, 30))
    draw = ImageDraw.Draw(image)
    draw.text((24, 160), source.name[:40], fill=(232, 234, 242))
    image.save(dest, format="PNG")
    return dest


def open_with_default(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
        return
    proc_popen(["xdg-open", str(path)])


def show_in_folder(path: Path) -> None:
    if os.name == "nt":
        proc_popen(["explorer", "/select,", str(path)])
        return
    proc_popen(["xdg-open", str(path.parent)])
