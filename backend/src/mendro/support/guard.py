"""StepGuard: exception boundary, failure counting, and threshold logging.

Leaf support module: standard library only. Catches Exception only (never BaseException)
so third-party adapters and scheduled ticks do not terminate the process on transient
failures while critical system signals (KeyboardInterrupt, SystemExit) propagate.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any, TypeVar

__all__ = [
    "CONSECUTIVE_FAILURE_WARNING",
    "MISFIRE_GRACE_FRACTION",
    "StepGuard",
    "ThresholdAlert",
]

logger = logging.getLogger(__name__)

# After this many consecutive failures in a guarded step, log one WARNING.
CONSECUTIVE_FAILURE_WARNING: int = 3

# Misfire grace time as a fraction of the scheduling interval.
MISFIRE_GRACE_FRACTION: float = 0.5

_T = TypeVar("_T")


class StepGuard:
    """Guards execution of a named step with failure counting and threshold logging.

    Runs a callable inside a try/except Exception boundary, counts total failures,
    tracks consecutive failures, and applies the logging policy:
      - Log WARNING once per failure run at the consecutive failure threshold.
      - Log INFO once upon recovery after reaching or exceeding the threshold.
      - Include exception type and message in the warning; do not log stack traces.
      - Never catch BaseException (e.g. KeyboardInterrupt, SystemExit).
    """

    def __init__(
        self,
        name: str,
        *,
        logger: logging.Logger | None = None,
        consecutive_warning: int = CONSECUTIVE_FAILURE_WARNING,
    ) -> None:
        self.name = name
        self.logger = logger or logging.getLogger(__name__)
        self.consecutive_warning = consecutive_warning

        self._lock = threading.Lock()
        self._failures: int = 0
        self._consecutive_failures: int = 0

    @property
    def failures(self) -> int:
        """Total number of caught failures."""
        with self._lock:
            return self._failures

    @property
    def consecutive_failures(self) -> int:
        """Current run of consecutive failures."""
        with self._lock:
            return self._consecutive_failures

    def run(self, fn: Callable[..., _T], *args: Any, **kwargs: Any) -> tuple[bool, _T | None]:
        """Execute *fn* inside the guarded boundary.

        Args:
            fn: Callable to execute.
            *args: Positional arguments for *fn*.
            **kwargs: Keyword arguments for *fn*.

        Returns:
            tuple[bool, _T | None]: (True, result) on success, (False, None) on failure.
        """
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            # Documented catch-all for step failure isolation: scheduled background steps
            # must never die on third-party adapter errors. BaseException propagates immediately.
            with self._lock:
                self._failures += 1
                self._consecutive_failures += 1
                consecutive = self._consecutive_failures

            if consecutive == self.consecutive_warning:
                exc_detail = (
                    f" ({type(exc).__name__}: {exc})" if str(exc) else f" ({type(exc).__name__})"
                )
                self.logger.warning(
                    "%s has failed %d consecutive times%s",
                    self.name,
                    self.consecutive_warning,
                    exc_detail,
                )
            return False, None

        with self._lock:
            prev = self._consecutive_failures
            self._consecutive_failures = 0

        if prev >= self.consecutive_warning:
            self.logger.info(
                "%s recovered after %d consecutive failures",
                self.name,
                prev,
            )
        return True, result


class ThresholdAlert:
    """Manages threshold logging for consecutive anomalous events.

    Tracks consecutive event occurrences and enforces:
      - Log WARNING once per occurrence run when reaching the warning threshold.
      - Suppress repeated warnings on subsequent occurrences while still anomalous.
      - Log INFO once upon recovery if the warning threshold had been reached.
    """

    def __init__(
        self,
        name: str,
        *,
        logger: logging.Logger | None = None,
        threshold: int = 1,
        warning_format: str = "%s: %s (consecutive: %d)",
        recovery_format: str = "%s recovered after %d consecutive occurrences",
    ) -> None:
        self.name = name
        self.logger = logger or logging.getLogger(__name__)
        self.threshold = threshold
        self.warning_format = warning_format
        self.recovery_format = recovery_format

        self._lock = threading.Lock()
        self._total: int = 0
        self._consecutive: int = 0

    @property
    def total(self) -> int:
        """Total number of triggered occurrences."""
        with self._lock:
            return self._total

    @property
    def consecutive(self) -> int:
        """Current run of consecutive occurrences."""
        with self._lock:
            return self._consecutive

    def trigger(self, detail: str = "") -> int:
        """Record an anomalous occurrence.

        Returns:
            int: Updated consecutive count.
        """
        with self._lock:
            self._total += 1
            self._consecutive += 1
            consecutive = self._consecutive

        if consecutive == self.threshold:
            self.logger.warning(self.warning_format, self.name, detail, consecutive)
        return consecutive

    def recover(self) -> int:
        """Record recovery from the anomalous condition.

        Returns:
            int: Previous consecutive count before reset.
        """
        with self._lock:
            prev = self._consecutive
            self._consecutive = 0

        if prev >= self.threshold:
            self.logger.info(self.recovery_format, self.name, prev)
        return prev
