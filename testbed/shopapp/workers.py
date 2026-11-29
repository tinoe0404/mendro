"""Background workers and timing protocols for testbed shopapp."""

from __future__ import annotations

import time
from typing import Protocol


class Sleeper(Protocol):
    """Protocol for sleeping delays."""

    def sleep(self, seconds: float) -> None: ...


class TimeSleeper:
    """Real wall-clock sleeper using time.sleep."""

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)
