"""Input validation and snapping rules for generation settings."""

from __future__ import annotations

from typing import Any


class ValidationError(ValueError):
    """Raised when user-supplied generation settings are invalid."""


def snap_multiple(value: int, multiple: int = 32, minimum: int = 32) -> int:
    value = int(value)
    if value < minimum:
        value = minimum
    snapped = int(round(value / multiple) * multiple)
    return max(minimum, snapped)


def snap_size(width: int, height: int, multiple: int = 32) -> tuple[int, int]:
    return snap_multiple(width, multiple), snap_multiple(height, multiple)


def wan_frame_count(frames: int) -> int:
    """Wan models require frame counts of the form 4n+1."""
    frames = max(1, int(frames))
    n = max(0, round((frames - 1) / 4))
    return 4 * n + 1


def clamp_count(count: int, lo: int = 1, hi: int = 12) -> int:
    return max(lo, min(hi, int(count)))


def clamp_takes(takes: int) -> int:
    return clamp_count(takes, 1, 4)


MUSIC_LENGTH_LIMITS = {
    "ace-step-1.5-turbo": 180,
    "ace-step": 180,
    "stable-audio-open": 47,
    "stable-audio": 47,
}


def clamp_music_length(model: str, seconds: float) -> float:
    seconds = float(seconds)
    if seconds <= 0:
        raise ValidationError("Length must be greater than zero.")
    key = (model or "").lower()
    limit = 180.0
    for name, max_s in MUSIC_LENGTH_LIMITS.items():
        if name in key:
            limit = float(max_s)
            break
    return min(seconds, limit)


def validate_image_settings(settings: dict[str, Any]) -> dict[str, Any]:
    out = dict(settings)
    width = int(out.get("width") or 1024)
    height = int(out.get("height") or 1024)
    out["width"], out["height"] = snap_size(width, height)
    out["count"] = clamp_count(int(out.get("count") or 1))
    out["steps"] = max(1, int(out.get("steps") or 4))
    seed = out.get("seed", -1)
    out["seed"] = int(seed) if seed is not None else -1
    return out


def validate_video_settings(settings: dict[str, Any]) -> dict[str, Any]:
    out = dict(settings)
    model = str(out.get("model") or "").lower()
    frames = int(out.get("frames") or 49)
    if "wan" in model:
        frames = wan_frame_count(frames)
    out["frames"] = max(1, frames)
    width = int(out.get("width") or 832)
    height = int(out.get("height") or 480)
    out["width"], out["height"] = snap_size(width, height, 16)
    out["steps"] = max(1, int(out.get("steps") or 20))
    return out


def validate_music_settings(settings: dict[str, Any]) -> dict[str, Any]:
    out = dict(settings)
    model = str(out.get("model") or "ace-step-1.5-turbo")
    out["length"] = clamp_music_length(model, float(out.get("length") or 60))
    out["takes"] = clamp_takes(int(out.get("takes") or 1))
    return out
