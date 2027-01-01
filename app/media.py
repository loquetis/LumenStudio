"""Generate tiny placeholder media for mock/demo engines."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw


PALETTE = [
    (109, 94, 252),
    (61, 214, 140),
    (245, 185, 66),
    (240, 113, 120),
    (88, 166, 255),
]


def write_png(path: Path, width: int, height: int, title: str, seed: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    color = PALETTE[abs(seed) % len(PALETTE)]
    img = Image.new("RGB", (max(32, width), max(32, height)), (12, 13, 18))
    draw = ImageDraw.Draw(img)
    margin = max(12, width // 20)
    draw.rounded_rectangle((margin, margin, width - margin, height - margin), radius=24, fill=color)
    draw.rounded_rectangle(
        (margin + 18, margin + 18, width - margin - 18, height - margin - 18),
        radius=18,
        fill=(20, 22, 32),
    )
    text = title[:48] or "Lumen Studio"
    draw.text((margin + 36, height // 2 - 10), text, fill=(232, 234, 242))
    img.save(path, format="PNG")
    return path


def write_wav(path: Path, seconds: float = 1.0, freq: float = 440.0, rate: int = 24000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = max(1, int(seconds * rate))
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        frames = bytearray()
        for i in range(n):
            sample = int(12000 * math.sin(2 * math.pi * freq * (i / rate)))
            frames += struct.pack("<h", sample)
        handle.writeframes(bytes(frames))
    return path


def write_mp4_placeholder(path: Path, ffmpeg_engine, seconds: float = 1.0, width: int = 320, height: int = 240) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        ffmpeg_engine.write_color_mp4(path, seconds=seconds, width=width, height=height)
    except Exception:
        # Fall back to a PNG renamed only if ffmpeg is missing; tests that need mp4 use ffmpeg.
        write_png(path.with_suffix(".png"), width, height, "video", 2)
        path.write_bytes(path.with_suffix(".png").read_bytes())
    return path
