"""Run a script that lives inside a configurable virtual environment."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Callable

from app.proc import popen as proc_popen


class VenvRunnerError(RuntimeError):
    pass


def venv_python(venv_dir: str | Path) -> Path:
    root = Path(venv_dir)
    if os.name == "nt":
        candidates = [
            root / "Scripts" / "python.exe",
            root / "Scripts" / "python.cmd",
            root / "python.exe",
            root / "python.cmd",
        ]
    else:
        candidates = [root / "bin" / "python", root / "bin" / "python3", root / "python"]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    # Allow tests to point at a folder that only contains a python shim named python.
    for name in ("python", "python.exe", "python3"):
        candidate = root / name
        if candidate.exists():
            return candidate
    raise VenvRunnerError(f"No Python interpreter found in venv: {root}")


class VenvRunner:
    def __init__(self, venv_dir: str | Path, timeout: float = 600.0) -> None:
        self.venv_dir = Path(venv_dir)
        self.timeout = timeout

    def run(
        self,
        script: str | Path,
        args: list[str] | None = None,
        on_line: Callable[[str], None] | None = None,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        python = venv_python(self.venv_dir)
        script_path = Path(script)
        if not script_path.is_absolute():
            script_path = self.venv_dir / script_path
        if not script_path.exists():
            raise VenvRunnerError(f"Script not found: {script_path}")
        cmd = [str(python), str(script_path), *(args or [])]
        merged = os.environ.copy()
        if env:
            merged.update(env)
        proc = proc_popen(
            cmd,
            cwd=str(cwd or self.venv_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=merged,
        )
        lines: list[str] = []
        assert proc.stdout is not None
        try:
            from app.proc import iter_process_lines, normalize_progress_line

            for line in iter_process_lines(proc.stdout):
                cleaned = normalize_progress_line(line)
                if not cleaned:
                    continue
                lines.append(cleaned + "\n")
                if on_line:
                    on_line(cleaned)
            proc.wait(timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            raise VenvRunnerError(f"Timed out running {script_path}") from exc
        output = "".join(lines)
        if proc.returncode != 0:
            raise VenvRunnerError(output or f"Exit code {proc.returncode}")
        return subprocess.CompletedProcess(cmd, proc.returncode, output, "")


def parse_progress(line: str) -> float | None:
    text = line.strip().lower()
    if "progress" in text:
        for token in text.replace("%", " %").split():
            try:
                value = float(token)
            except ValueError:
                continue
            if 0 <= value <= 1:
                return value
            if 1 < value <= 100:
                return value / 100.0
    if "/" in text and "chunk" in text:
        parts = text.replace("chunk", " ").replace(":", " ").split()
        for part in parts:
            if "/" in part:
                left, right = part.split("/", 1)
                try:
                    return max(0.0, min(1.0, float(left) / float(right)))
                except ValueError:
                    continue
    return None
