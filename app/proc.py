"""Shared subprocess helpers. On Windows every child process must hide its console."""

from __future__ import annotations

import os
import subprocess
from typing import Any

# CREATE_NO_WINDOW. Defined here so tests can assert the value even on Linux.
CREATE_NO_WINDOW = 0x08000000


def no_window_flags() -> int:
    """Return subprocess creation flags that suppress console windows on Windows."""
    if os.name == "nt":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", CREATE_NO_WINDOW))
    return 0


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if extra:
        env.update(extra)
    return env


def prepare_text_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    kwargs.setdefault("creationflags", no_window_flags())
    if kwargs.get("text") or kwargs.get("universal_newlines"):
        kwargs.setdefault("encoding", "utf-8")
        kwargs.setdefault("errors", "replace")
    env = kwargs.get("env")
    merged = child_env()
    if env:
        merged.update(env)
        merged["PYTHONIOENCODING"] = "utf-8"
    kwargs["env"] = merged
    return kwargs


def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, **prepare_text_kwargs(kwargs))


def popen(cmd: list[str], **kwargs: Any) -> subprocess.Popen[str]:
    return subprocess.Popen(cmd, **prepare_text_kwargs(kwargs))


def iter_process_lines(stream: Any):
    """Yield subprocess output, treating tqdm carriage returns as line breaks."""
    buf = ""
    while True:
        chunk = stream.read(256)
        if not chunk:
            if buf.strip():
                yield buf
            break
        if isinstance(chunk, bytes):
            chunk = chunk.decode("utf-8", errors="replace")
        buf += chunk
        while True:
            cuts = [index for index in (buf.find("\n"), buf.find("\r")) if index >= 0]
            if not cuts:
                break
            index = min(cuts)
            line = buf[:index]
            buf = buf[index + 1 :]
            if line.strip():
                yield line


def normalize_progress_line(line: str) -> str | None:
    import re

    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line or "")
    text = text.replace("\r", " ").strip()
    if not text:
        return None
    if "it/s" in text or "%|" in text or "█" in text or "â" in text:
        match = re.search(r"(\d+)\s*%", text)
        return f"progress {match.group(1)}%" if match else None
    return text
