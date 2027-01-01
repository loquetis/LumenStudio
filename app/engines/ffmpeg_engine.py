"""ffmpeg / ffprobe helpers for edit, mix, captions and sample generation."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.proc import run as proc_run


class FFmpegError(RuntimeError):
    pass


class FFmpegEngine:
    def __init__(self, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> None:
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe

    def available(self) -> bool:
        return shutil.which(self.ffmpeg) is not None or Path(self.ffmpeg).exists()

    def run(self, args: list[str], timeout: float = 120.0) -> subprocess.CompletedProcess[str]:
        cmd = [self.ffmpeg, "-y", *args]
        proc = proc_run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        if proc.returncode != 0:
            raise FFmpegError(proc.stderr or proc.stdout or "ffmpeg failed")
        return proc

    def probe(self, path: str | Path) -> dict[str, Any]:
        proc = proc_run(
            [self.ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            raise FFmpegError(proc.stderr or "ffprobe failed")
        return json.loads(proc.stdout or "{}")

    def duration(self, path: str | Path) -> float:
        info = self.probe(path)
        return float(info.get("format", {}).get("duration") or 0)

    def cut(self, src: Path, dest: Path, start: float, end: float) -> Path:
        self.run(["-ss", str(start), "-to", str(end), "-i", str(src), "-c", "copy", str(dest)])
        return dest

    def join(self, inputs: list[Path], dest: Path) -> Path:
        listing = dest.with_suffix(".txt")
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in inputs), encoding="utf-8")
        self.run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(dest)])
        return dest

    def normalize(self, src: Path, dest: Path, lufs: float = -14.0, true_peak: float = -1.0) -> Path:
        self.run(["-i", str(src), "-af", f"loudnorm=I={lufs}:TP={true_peak}:LRA=11", str(dest)])
        return dest

    def mix(self, voice: Path, music: Path, dest: Path) -> Path:
        self.run(
            [
                "-i",
                str(voice),
                "-i",
                str(music),
                "-filter_complex",
                "[1:a]volume=0.25[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2",
                str(dest),
            ]
        )
        return dest

    def caption(self, video: Path, srt: Path, dest: Path) -> Path:
        self.run(["-i", str(video), "-vf", f"subtitles={srt.as_posix()}", str(dest)])
        return dest

    def convert(self, src: Path, dest: Path) -> Path:
        self.run(["-i", str(src), str(dest)])
        return dest

    def write_silence_wav(self, dest: Path, seconds: float = 1.0, rate: int = 24000) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.run(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:sample_rate={rate}:duration={seconds}",
                str(dest),
            ]
        )
        return dest

    def write_color_mp4(self, dest: Path, seconds: float = 1.0, width: int = 320, height: int = 240) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.run(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c=0x6d5efc:s={width}x{height}:d={seconds}",
                "-pix_fmt",
                "yuv420p",
                str(dest),
            ]
        )
        return dest
