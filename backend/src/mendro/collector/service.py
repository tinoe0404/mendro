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
from mendro.collector.ports import SampleExporter, SamplePruner, SampleStore, TrackerFeed
from mendro.config.settings import CollectorSettings
from mendro.models.clock import Clock
from mendro.models.core import Sample
from mendro.support.guard import (
    CONSECUTIVE_FAILURE_WARNING,
    MISFIRE_GRACE_FRACTION,
    StepGuard,
)

__all__ = ["CONSECUTIVE_FAILURE_WARNING", "CollectorService", "CollectorStats"]

logger = logging.getLogger(__name__)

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
        tracker_feed: TrackerFeed | None = None,
    ) -> None:
        self._collector = collector
        self._store = store
        self._clock = clock
        self._settings = settings
        self._exporter = exporter
        self._pruner = pruner
        self._scheduler: Any = scheduler if scheduler is not None else BackgroundScheduler()
        self._tracker_feed = tracker_feed

        # Step guards for failure isolation and threshold logging.
        self._guards: dict[str, StepGuard] = {
            "collect": StepGuard("collect", logger=logger),
            "store": StepGuard("store", logger=logger),
            "export": StepGuard("export", logger=logger),
            "prune": StepGuard("prune", logger=logger),
            "tracker_feed": StepGuard("tracker_feed", logger=logger),
        }

        # Mutable counters, guarded by _lock.
        self._lock = threading.Lock()
        self._ticks: int = 0
        self._stored: int = 0
        self._pruned_rows: int = 0
        self._last_success_at: float | None = None
        self._collect_ticks: int = 0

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
                collect_failures=self._guards["collect"].failures,
                store_failures=self._guards["store"].failures,
                export_failures=self._guards["export"].failures,
                prune_failures=self._guards["prune"].failures,
                pruned_rows=self._pruned_rows,
                consecutive_collect_failures=self._guards["collect"].consecutive_failures,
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

        # --- Tracker feed (optional, read-only; never crashes the loop) ---
        # Runs every N collect ticks so a slow walk cannot delay collection.
        # After LLM runs, llm_running-gated skips mean growth may remain "unknown"
        # until enough post-LLM samples accrue.
        if self._tracker_feed is not None:
            with self._lock:
                collect_tick = self._collect_ticks
                self._collect_ticks += 1
            every_n = self._settings.tracker_feed_every_n_ticks
            if collect_tick % every_n == 0:
                feed = self._tracker_feed
                self._guarded("tracker_feed", lambda: feed.sample_once())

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
        """Run *fn* inside a single exception boundary via StepGuard.

        Catches Exception only (never BaseException) so that KeyboardInterrupt
        and SystemExit propagate immediately.
        """
        guard = self._guards.get(step)
        if guard is None:
            guard = StepGuard(step, logger=logger)
            self._guards[step] = guard
        return guard.run(fn)
