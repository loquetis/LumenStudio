"""Delete-to-recycle-bin helper, with a test double."""

from __future__ import annotations

import shutil
from pathlib import Path


class RecycleBin:
    def send(self, path: str | Path) -> None:
        target = Path(path)
        if not target.exists():
            raise FileNotFoundError(str(target))
        try:
            from send2trash import send2trash

            send2trash(str(target))
        except Exception:
            # Last-resort fallback still avoids a silent unlink on unexpected platforms.
            trash = Path.home() / ".lumen-studio" / "recycle"
            trash.mkdir(parents=True, exist_ok=True)
            dest = trash / target.name
            if dest.exists():
                dest = trash / f"{target.stem}-{target.stat().st_mtime_ns}{target.suffix}"
            shutil.move(str(target), str(dest))

    def contains(self, path: str | Path) -> bool:
        return not Path(path).exists()


class FakeRecycleBin(RecycleBin):
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.items: list[Path] = []

    def send(self, path: str | Path) -> None:
        target = Path(path)
        if not target.exists():
            raise FileNotFoundError(str(target))
        dest = self.root / target.name
        if dest.exists():
            dest = self.root / f"{target.stem}-{len(self.items)}{target.suffix}"
        shutil.move(str(target), str(dest))
        self.items.append(target)

    def contains(self, path: str | Path) -> bool:
        original = Path(path)
        if original.exists():
            return False
        return any(item.name == original.name or item == original for item in self.items) or (
            self.root / original.name
        ).exists()
