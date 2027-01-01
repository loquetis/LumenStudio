"""Invoke F5-TTS, VoxCPM2 and Qwen3-TTS the way VideoScope does."""

from __future__ import annotations

import os
from pathlib import Path

from app.engines.venv_runner import venv_python


class VoiceError(RuntimeError):
    pass


def engine_dir_for(settings, engine: str) -> Path:
    key = (engine or "f5-tts").lower()
    if "vox" in key:
        raw = settings.get("voxcpm2_venv") or ""
    elif "qwen" in key:
        raw = settings.get("qwen3_tts_venv") or ""
    else:
        raw = settings.get("f5_tts_venv") or ""
    if not raw:
        raise VoiceError(f"No folder configured for voice engine {engine}.")
    return Path(raw)


def resolve_voice_ref(settings, choice: str | None = None) -> tuple[Path, Path]:
    """Return (wav, txt) for the selected reference. Defaults follow VideoScope."""
    explicit_wav = settings.get("voice_ref_wav") or ""
    explicit_txt = settings.get("voice_ref_txt") or ""
    if choice and Path(str(choice)).suffix.lower() == ".wav":
        wav = Path(choice)
        txt = Path(explicit_txt) if explicit_txt else wav.with_suffix(".txt")
        return wav, txt
    root = Path(settings.get("f5_tts_venv") or "")
    ref = root / "ref"
    current = (ref / "ref_main.wav", ref / "corey_ref_seg.txt")
    previous = (ref / "backup_20261202" / "ref_main.wav", ref / "backup_20261202" / "corey_ref_seg.txt")
    picked = (choice or settings.get("voice_ref") or "current").lower()
    wav, txt = previous if picked in {"previous", "nov27", "nov-27"} else current
    if explicit_wav:
        wav = Path(explicit_wav)
    if explicit_txt:
        txt = Path(explicit_txt)
    return wav, txt


def build_clone_command(engine_dir: Path, ref_wav: Path, ref_txt: Path, script: Path, out_wav: Path, seed: int = 42, speed: float = 1.0) -> list[str]:
    bat = engine_dir / "clone.bat"
    clone_py = engine_dir / "clone.py"
    if os.name == "nt" and bat.exists():
        cmd = ["cmd", "/c", str(bat), str(ref_wav), str(ref_txt), str(script), str(out_wav), "--seed", str(seed)]
        if speed != 1.0:
            cmd += ["--speed", str(speed)]
        return cmd
    if clone_py.exists():
        python = venv_python(engine_dir) if (engine_dir / "Scripts").exists() or (engine_dir / "bin").exists() or (engine_dir / ".venv").exists() else None
        if python is None:
            nested = engine_dir / ".venv"
            python = venv_python(nested) if nested.exists() else venv_python(engine_dir)
        cmd = [
            str(python),
            str(clone_py),
            "--ref",
            str(ref_wav),
            "--ref-text-file",
            str(ref_txt),
            "--script",
            str(script),
            "--out",
            str(out_wav),
            "--seed",
            str(seed),
        ]
        if speed != 1.0:
            cmd += ["--speed", str(speed)]
        return cmd
    raise VoiceError(f"Neither clone.bat nor clone.py was found in {engine_dir}.")


def run_clone(engine_dir: Path, cmd: list[str], on_line=None, timeout: float = 600.0) -> None:
    import subprocess

    from app.proc import iter_process_lines, normalize_progress_line, popen

    proc = popen(
        cmd,
        cwd=str(engine_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8"),
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in iter_process_lines(proc.stdout):
        cleaned = normalize_progress_line(line)
        if not cleaned:
            continue
        lines.append(cleaned + "\n")
        if on_line:
            on_line(cleaned)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        raise VoiceError("Voice engine timed out.") from exc
    if proc.returncode != 0:
        raise VoiceError("".join(lines)[-800:] or f"Voice engine exited {proc.returncode}")
