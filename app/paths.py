"""Resolve files that must exist on disk, including inside a PyInstaller build."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_roots() -> list[Path]:
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    roots.append(Path(__file__).resolve().parent.parent)
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
        roots.append(Path(sys.executable).resolve().parent / "_internal")
    # Preserve order while dropping duplicates.
    seen: set[Path] = set()
    unique: list[Path] = []
    for root in roots:
        resolved = root.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(resolved)
    return unique


def find_bundled_file(*relative: str) -> Path | None:
    for root in resource_roots():
        candidate = root.joinpath(*relative)
        if candidate.is_file():
            return candidate
    return None


def transcribe_script_path(configured: str | None = None) -> Path:
    if configured:
        chosen = Path(configured)
        if chosen.is_file():
            return chosen
    found = find_bundled_file("app", "tools", "transcribe.py")
    if found is not None:
        return found
    return Path(__file__).resolve().parent / "tools" / "transcribe.py"
