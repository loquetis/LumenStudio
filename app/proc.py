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


def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    kwargs.setdefault("creationflags", no_window_flags())
    return subprocess.run(cmd, **kwargs)


def popen(cmd: list[str], **kwargs: Any) -> subprocess.Popen[str]:
    kwargs.setdefault("creationflags", no_window_flags())
    return subprocess.Popen(cmd, **kwargs)
