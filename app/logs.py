"""Live log stream with filters, export, and secret redaction."""

from __future__ import annotations

import re
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from app.clock import Clock
from app.db import Database


SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password|webhook)[=: ]+\S+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+"),
    re.compile(r"https://hooks\.[^\s]+"),
]


def redact(text: str) -> str:
    out = text
    for pattern in SECRET_PATTERNS:
        out = pattern.sub("[redacted]", out)
    return out


@dataclass
class LogLine:
    ts: float
    source: str
    level: str
    message: str
    job_id: int | None = None
    local_time: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


SOURCE_ALIASES = {
    "app": "app",
    "comfy": "comfy",
    "comfyui": "comfy",
    "tts": "tts",
    "f5": "tts",
    "voxcpm": "tts",
    "qwen": "tts",
    "whisper": "whisper",
    "ffmpeg": "ffmpeg",
    "gpu": "gpu",
    "lmstudio": "lmstudio",
    "llm": "lmstudio",
}


def parse_engine_line(raw: str, default_source: str = "app") -> tuple[str, str, str]:
    """Return (source, level, message) from a raw engine line."""
    text = raw.rstrip("\n")
    source = default_source
    level = "info"
    lowered = text.lower()
    if "error" in lowered or "traceback" in lowered or "exception" in lowered:
        level = "error"
    elif "warn" in lowered:
        level = "warning"
    for key, mapped in SOURCE_ALIASES.items():
        if lowered.startswith(key) or f"[{key}]" in lowered:
            source = mapped
            break
    return source, level, text


class LogBus:
    def __init__(
        self,
        db: Database | None = None,
        clock: Clock | None = None,
        maxlen: int = 5000,
        log_dir: Path | None = None,
    ) -> None:
        self.db = db
        self.clock = clock or Clock()
        self.maxlen = maxlen
        self.log_dir = Path(log_dir) if log_dir else None
        if self.log_dir:
            self.log_dir.mkdir(parents=True, exist_ok=True)
        self._lines: deque[LogLine] = deque(maxlen=maxlen)
        self._lock = threading.RLock()
        self._listeners: list[Callable[[LogLine], None]] = []

    def subscribe(self, callback: Callable[[LogLine], None]) -> None:
        self._listeners.append(callback)

    def emit(
        self,
        message: str,
        source: str = "app",
        level: str = "info",
        job_id: int | None = None,
    ) -> LogLine:
        now = self.clock.time()
        local = datetime.fromtimestamp(now).strftime("%H:%M:%S")
        line = LogLine(
            ts=now,
            source=source,
            level=level,
            message=redact(message),
            job_id=job_id,
            local_time=local,
        )
        with self._lock:
            self._lines.append(line)
        if self.db is not None:
            self.db.execute(
                "INSERT INTO logs(ts, source, level, job_id, message) VALUES (?, ?, ?, ?, ?)",
                (line.ts, line.source, line.level, line.job_id, line.message),
            )
        if self.log_dir and job_id is not None:
            path = self.log_dir / f"job-{job_id}.log"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(f"{line.local_time}  {line.source:<8} {line.message}\n")
        for listener in list(self._listeners):
            try:
                listener(line)
            except Exception:
                pass
        return line

    def ingest_raw(self, raw: str, default_source: str = "app", job_id: int | None = None) -> LogLine:
        source, level, message = parse_engine_line(raw, default_source)
        return self.emit(message, source=source, level=level, job_id=job_id)

    def lines(
        self,
        source: str | None = None,
        level: str | None = None,
        job_id: int | None = None,
        search: str | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._lines)
        if source and source != "all":
            items = [ln for ln in items if ln.source == source]
        if level and level != "all":
            items = [ln for ln in items if ln.level == level]
        if job_id is not None:
            items = [ln for ln in items if ln.job_id == job_id]
        if search:
            needle = search.lower()
            items = [ln for ln in items if needle in ln.message.lower()]
        return [ln.to_dict() for ln in items[-limit:]]

    def export(
        self,
        source: str | None = None,
        level: str | None = None,
        job_id: int | None = None,
        search: str | None = None,
    ) -> str:
        rows = self.lines(source=source, level=level, job_id=job_id, search=search, limit=self.maxlen)
        out = []
        for row in rows:
            job = f" job={row['job_id']}" if row.get("job_id") is not None else ""
            out.append(f"{row['local_time']}  {row['source']:<8} {row['level']:<7}{job}  {row['message']}")
        text = "\n".join(out) + ("\n" if out else "")
        return redact(text)

    def load_history(self, limit: int = 500) -> None:
        if self.db is None:
            return
        rows = self.db.query("SELECT ts, source, level, job_id, message FROM logs ORDER BY id DESC LIMIT ?", (limit,))
        with self._lock:
            for row in reversed(rows):
                local = datetime.fromtimestamp(row["ts"]).strftime("%H:%M:%S")
                self._lines.append(
                    LogLine(
                        ts=row["ts"],
                        source=row["source"],
                        level=row["level"],
                        message=row["message"],
                        job_id=row["job_id"],
                        local_time=local,
                    )
                )


def explain_error(message: str) -> dict[str, str]:
    lowered = message.lower()
    if "out of memory" in lowered or "oom" in lowered or "cuda" in lowered and "memory" in lowered:
        return {
            "title": "Out of VRAM",
            "detail": "The GPU ran out of memory.",
            "fix": "Retry in low-VRAM mode, close other GPU apps, or pick a smaller model.",
        }
    if "connection" in lowered or "refused" in lowered:
        return {
            "title": "Engine not reachable",
            "detail": "Lumen Studio could not reach the engine.",
            "fix": "Check the path and port in Settings, then start the engine.",
        }
    return {
        "title": "Job failed",
        "detail": message,
        "fix": "Open the job log for the engine output, then retry.",
    }
