"""CollectorService: tick-based scheduler for collect → store → export.

Owns the APScheduler loop and a periodic retention prune. Each step in a tick
is guarded so that one failure never kills the loop or prevents later steps
from running. The service exposes thread-safe ``stats()`` for monitoring.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from types import TracebackType
from typing import Any, TypeVar

from apscheduler.schedulers.background import (  # type: ignore[import-untyped]  # APScheduler has no py.typed marker
    BackgroundScheduler,
)
from pydantic import BaseModel, ConfigDict, Field

from mendro.collector.collector import Collector
from mendro.collector.ports import SampleExporter, SamplePruner, SampleStore
from mendro.config.settings import CollectorSettings
from mendro.models.clock import Clock
from mendro.models.core import Sample

__all__ = ["CONSECUTIVE_FAILURE_WARNING", "CollectorService", "CollectorStats"]

logger = logging.getLogger(__name__)

# After this many consecutive failures in a guarded step, log one WARNING.
CONSECUTIVE_FAILURE_WARNING: int = 3

# Misfire grace time is half the collection interval.
MISFIRE_GRACE_FRACTION: float = 0.5

_T = TypeVar("_T")


# ---------------------------------------------------------------------------
# Stats model
# ---------------------------------------------------------------------------


class CollectorStats(BaseModel):
    """Immutable snapshot of service counters, safe to read from any thread."""

    model_config = ConfigDict(frozen=True)

    ticks: int = Field(ge=0)
    stored: int = Field(ge=0)
    collect_failures: int = Field(ge=0)
    store_failures: int = Field(ge=0)
    export_failures: int = Field(ge=0)
    prune_failures: int = Field(ge=0)
    pruned_rows: int = Field(ge=0)
    consecutive_collect_failures: int = Field(ge=0)
    last_success_at: float | None = None


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class CollectorService:
    """Runs collect → store → export on a schedule with failure isolation.

    Usage::

        svc = CollectorService(collector, store, clock, settings)
        svc.start()      # or:  with svc:
        ...
        svc.stop()
    """

    def __init__(
        self,
        collector: Collector,
        store: SampleStore,
        clock: Clock,
        settings: CollectorSettings,
        exporter: SampleExporter | None = None,
        pruner: SamplePruner | None = None,
        scheduler: Any = None,
        # Any: APScheduler's BaseScheduler has no type stubs, so we accept Any
        # to allow both real schedulers and test fakes without import-time errors.
    ) -> None:
        self._collector = collector
        self._store = store
        self._clock = clock
        self._settings = settings
        self._exporter = exporter
        self._pruner = pruner
        self._scheduler: Any = scheduler if scheduler is not None else BackgroundScheduler()

        # Mutable counters, guarded by _lock.
        self._lock = threading.Lock()
        self._ticks: int = 0
        self._stored: int = 0
        self._collect_failures: int = 0
        self._store_failures: int = 0
        self._export_failures: int = 0
        self._prune_failures: int = 0
        self._pruned_rows: int = 0
        self._consecutive_collect: int = 0
        self._consecutive_store: int = 0
        self._consecutive_export: int = 0
        self._consecutive_prune: int = 0
        self._last_success_at: float | None = None

        # Lifecycle flags (also guarded by _lock).
        self._started: bool = False
        self._stopped: bool = False

    # -- Public API ---------------------------------------------------------

    def stats(self) -> CollectorStats:
        """Return an immutable snapshot of service counters."""
        with self._lock:
            return CollectorStats(
                ticks=self._ticks,
                stored=self._stored,
                collect_failures=self._collect_failures,
                store_failures=self._store_failures,
                export_failures=self._export_failures,
                prune_failures=self._prune_failures,
                pruned_rows=self._pruned_rows,
                consecutive_collect_failures=self._consecutive_collect,
                last_success_at=self._last_success_at,
            )

    def tick(self) -> Sample | None:
        """Execute one collect → store → export cycle.

        Public so tests and the smoke CLI can call it directly without needing
        a running scheduler.

        Returns:
            The collected Sample on success, or None if warm-up or a collect failure.
        """
        with self._lock:
            self._ticks += 1

        # --- Lazy warm-up on first tick(s) ---
        if not self._collector.warmed_up:
            ok, _ = self._guarded("collect", self._collector.warm_up)
            return None

        # --- Collect ---
        ok, sample = self._guarded("collect", self._collector.collect)
        if not ok or sample is None:
            return None

        # --- Store ---
        store_ok, _ = self._guarded("store", lambda: self._store.add(sample))
        if store_ok:
            with self._lock:
                self._stored += 1
                self._last_success_at = self._clock.now()

        # --- Export (optional) ---
        if self._exporter is not None:
            exporter = self._exporter
            self._guarded("export", lambda: exporter.export(sample))

        return sample

    def prune_once(self) -> int:
        """Run one retention prune cycle.

        Returns:
            Number of rows pruned, or 0 on failure or if no pruner is configured.
        """
        if self._pruner is None:
            return 0

        cutoff = self._clock.now() - self._settings.retention_s
        pruner = self._pruner

        ok, result = self._guarded(
            "prune",
            lambda: pruner.prune(cutoff),
        )
        if ok and result is not None:
            with self._lock:
                self._pruned_rows += int(result)
            return int(result)
        return 0

    def start(self) -> None:
        """Start the scheduler with tick and (optionally) prune jobs.

        Raises:
            RuntimeError: If already started or already stopped.
        """
        with self._lock:
            if self._stopped:
                msg = "service is stopped; create a new instance"
                raise RuntimeError(msg)
            if self._started:
                msg = "service is already started"
                raise RuntimeError(msg)
            self._started = True

        misfire = max(1, int(self._settings.interval_s * MISFIRE_GRACE_FRACTION))

        self._scheduler.add_job(
            self.tick,
            trigger="interval",
            seconds=self._settings.interval_s,
            id="collector-tick",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=misfire,
        )

        if self._pruner is not None:
            # Prune once synchronously before scheduling.
            self.prune_once()
            self._scheduler.add_job(
                self.prune_once,
                trigger="interval",
                seconds=self._settings.prune_interval_s,
                id="collector-prune",
                max_instances=1,
                coalesce=True,
                misfire_grace_time=max(
                    1,
                    int(self._settings.prune_interval_s * MISFIRE_GRACE_FRACTION),
                ),
            )

        self._scheduler.start()

    def stop(self, wait: bool = True) -> None:
        """Stop the scheduler idempotently.

        Args:
            wait: If True, wait for running jobs to finish before returning.
        """
        with self._lock:
            if self._stopped:
                return
            was_started = self._started
            self._stopped = True

        if was_started:
            self._scheduler.shutdown(wait=wait)

    # -- Context manager ----------------------------------------------------

    def __enter__(self) -> CollectorService:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.stop()

    # -- Internal -----------------------------------------------------------

    def _guarded(self, step: str, fn: Callable[[], _T]) -> tuple[bool, _T | None]:
        """Run *fn* inside a single exception boundary.

        Catches ``Exception`` only (never ``BaseException``) so that
        ``KeyboardInterrupt`` and ``SystemExit`` propagate immediately.
        Each step ("collect", "store", "export", "prune") has its own
        failure counter and consecutive-failure tracker.

        Returns:
            (True, result) on success, (False, None) on failure.
        """
        try:
            result = fn()
            self._on_success(step)
            return True, result
        except Exception:
            self._on_failure(step)
            return False, None

    def _on_success(self, step: str) -> None:
        """Reset consecutive counter for *step* and log recovery if needed."""
        with self._lock:
            prev = self._get_consecutive(step)
            self._set_consecutive(step, 0)

        if prev >= CONSECUTIVE_FAILURE_WARNING:
            logger.info("%s recovered after %d consecutive failures", step, prev)

    def _on_failure(self, step: str) -> None:
        """Increment failure counters for *step* and log on threshold."""
        with self._lock:
            self._inc_failure(step)
            consecutive = self._inc_consecutive(step)

        if consecutive == CONSECUTIVE_FAILURE_WARNING:
            logger.warning(
                "%s has failed %d consecutive times",
                step,
                CONSECUTIVE_FAILURE_WARNING,
            )

    # -- Counter helpers (must be called under self._lock) ------------------

    def _inc_failure(self, step: str) -> None:
        if step == "collect":
            self._collect_failures += 1
        elif step == "store":
            self._store_failures += 1
        elif step == "export":
            self._export_failures += 1
        elif step == "prune":
            self._prune_failures += 1

    def _get_consecutive(self, step: str) -> int:
        if step == "collect":
            return self._consecutive_collect
        if step == "store":
            return self._consecutive_store
        if step == "export":
            return self._consecutive_export
        if step == "prune":
            return self._consecutive_prune
        return 0

    def _set_consecutive(self, step: str, value: int) -> None:
        if step == "collect":
            self._consecutive_collect = value
        elif step == "store":
            self._consecutive_store = value
        elif step == "export":
            self._consecutive_export = value
        elif step == "prune":
            self._consecutive_prune = value

    def _inc_consecutive(self, step: str) -> int:
        """Increment and return the new consecutive count."""
        if step == "collect":
            self._consecutive_collect += 1
            return self._consecutive_collect
        if step == "store":
            self._consecutive_store += 1
            return self._consecutive_store
        if step == "export":
            self._consecutive_export += 1
            return self._consecutive_export
        if step == "prune":
            self._consecutive_prune += 1
            return self._consecutive_prune
        return 0
