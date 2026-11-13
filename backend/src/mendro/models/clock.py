import time
from abc import ABC, abstractmethod


class Clock(ABC):
    @abstractmethod
    def now(self) -> float:
        """Return the current time in POSIX seconds."""


class SystemClock(Clock):
    def now(self) -> float:
        return time.time()


class FakeClock(Clock):
    def __init__(self, start_time: float = 0.0) -> None:
        self._current_time = float(start_time)

    def now(self) -> float:
        return self._current_time

    def advance(self, seconds: float) -> None:
        self._current_time += float(seconds)

    def set(self, timestamp: float) -> None:
        self._current_time = float(timestamp)
