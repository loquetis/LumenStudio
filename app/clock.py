"""Clock abstraction so timers can be tested with a fake clock."""

from __future__ import annotations

import time
from datetime import datetime, timezone


class Clock:
    """Wall-clock time source."""

    def time(self) -> float:
        return time.time()

    def monotonic(self) -> float:
        return time.monotonic()

    def now(self) -> datetime:
        return datetime.now().astimezone()

    def utcnow(self) -> datetime:
        return datetime.now(timezone.utc)

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class FakeClock(Clock):
    """Deterministic clock for unit tests."""

    def __init__(self, start: float = 1_704_067_200.0) -> None:
        self._t = float(start)
        self._mono = 0.0

    def time(self) -> float:
        return self._t

    def monotonic(self) -> float:
        return self._mono

    def now(self) -> datetime:
        return datetime.fromtimestamp(self._t).astimezone()

    def utcnow(self) -> datetime:
        return datetime.fromtimestamp(self._t, tz=timezone.utc)

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)

    def advance(self, seconds: float) -> None:
        self._t += float(seconds)
        self._mono += float(seconds)

    def set(self, timestamp: float) -> None:
        delta = float(timestamp) - self._t
        self._t = float(timestamp)
        self._mono += delta
