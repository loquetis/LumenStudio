"""Job and stage timers driven by an injectable clock."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.clock import Clock


@dataclass
class StageTimer:
    name: str
    started_at: float
    ended_at: float | None = None
    paused_at: float | None = None
    paused_total: float = 0.0

    def elapsed(self, now: float) -> float:
        end = self.ended_at if self.ended_at is not None else now
        paused = self.paused_total
        if self.paused_at is not None and self.ended_at is None:
            paused += max(0.0, end - self.paused_at)
        return max(0.0, end - self.started_at - paused)


@dataclass
class JobTimer:
    job_id: str
    clock: Clock
    started_at: float | None = None
    ended_at: float | None = None
    paused_at: float | None = None
    paused_total: float = 0.0
    load_seconds: float = 0.0
    generate_seconds: float = 0.0
    stages: dict[str, StageTimer] = field(default_factory=dict)
    last_elapsed: float = 0.0

    def start(self) -> None:
        if self.started_at is None:
            self.started_at = self.clock.time()

    def pause(self) -> None:
        if self.started_at is None or self.ended_at is not None:
            return
        if self.paused_at is None:
            self.paused_at = self.clock.time()

    def resume(self) -> None:
        if self.paused_at is None:
            return
        self.paused_total += max(0.0, self.clock.time() - self.paused_at)
        self.paused_at = None

    def stop(self) -> None:
        if self.started_at is None:
            self.start()
        if self.paused_at is not None:
            self.resume()
        self.ended_at = self.clock.time()
        self.last_elapsed = self.elapsed()

    def start_stage(self, name: str) -> None:
        self.stages[name] = StageTimer(name=name, started_at=self.clock.time())

    def stop_stage(self, name: str) -> float:
        stage = self.stages.get(name)
        if not stage:
            return 0.0
        stage.ended_at = self.clock.time()
        elapsed = stage.elapsed(self.clock.time())
        if name == "load":
            self.load_seconds = elapsed
        elif name == "generate":
            self.generate_seconds = elapsed
        return elapsed

    def elapsed(self) -> float:
        if self.started_at is None:
            return 0.0
        now = self.ended_at if self.ended_at is not None else self.clock.time()
        paused = self.paused_total
        if self.paused_at is not None and self.ended_at is None:
            paused += max(0.0, now - self.paused_at)
        value = max(0.0, now - self.started_at - paused)
        if value + 1e-9 < self.last_elapsed and self.ended_at is None:
            value = self.last_elapsed
        self.last_elapsed = max(self.last_elapsed, value)
        return self.last_elapsed

    def snapshot(self) -> dict[str, Any]:
        now = self.clock.time()
        return {
            "elapsed": self.elapsed(),
            "load_seconds": self.load_seconds,
            "generate_seconds": self.generate_seconds,
            "paused": self.paused_at is not None,
            "stages": {name: stage.elapsed(now) for name, stage in self.stages.items()},
        }


def format_hms(seconds: float | None) -> str:
    if seconds is None:
        return "--:--"
    total = max(0, int(round(float(seconds))))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
