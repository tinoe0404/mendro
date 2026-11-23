"""DetectorService: scheduled periodic retraining and atomic model swap.

Runs background retraining checks via APScheduler. Swaps newly calibrated ModelBundles
into the Detector atomically, leaving cold start as soon as sufficient baseline data
exists, and periodically refreshing the model to adapt to baseline evolution.
"""

from __future__ import annotations

import logging
import threading
from types import TracebackType
from typing import Any

from apscheduler.schedulers.background import (  # type: ignore[import-untyped]  # APScheduler has no py.typed marker
    BackgroundScheduler,
)
from pydantic import BaseModel, ConfigDict, Field

from mendro.config.settings import DetectorSettings
from mendro.detector.detector import Detector
from mendro.models.clock import Clock
from mendro.support.guard import MISFIRE_GRACE_FRACTION, StepGuard, ThresholdAlert

__all__ = ["DetectorService", "DetectorStats"]

logger = logging.getLogger(__name__)


class DetectorStats(BaseModel):
    """Immutable snapshot of detector service counters, safe to read from any thread."""

    model_config = ConfigDict(frozen=True)

    checks: int = Field(ge=0)
    retrain_successes: int = Field(ge=0)
    insufficient_data: int = Field(ge=0)
    starved: int = Field(default=0, ge=0)
    retrain_failures: int = Field(ge=0)
    scoring_failures: int = Field(ge=0)
    last_trained_at: float | None = None


class DetectorService:
    """Manages periodic model retraining and atomic swapping for the Detector.

    Usage::

        svc = DetectorService(detector, retrainer, clock, settings)
        svc.start()   # or: with svc:
        ...
        svc.stop()
    """

    def __init__(
        self,
        detector: Detector,
        retrainer: Any,
        clock: Clock,
        settings: DetectorSettings,
        scheduler: Any = None,
        # Any: Retrainer/BaseScheduler may be test doubles without formal protocol
    ) -> None:
        self._detector = detector
        self._retrainer = retrainer
        self._clock = clock
        self._settings = settings
        self._scheduler: Any = scheduler if scheduler is not None else BackgroundScheduler()

        # Step guard for retrain execution and threshold logging
        self._retrain_guard = StepGuard("retrain", logger=logger)

        # Thread-safe counters
        self._lock = threading.Lock()
        self._checks: int = 0
        self._retrain_successes: int = 0
        self._insufficient_data: int = 0
        self._starved: int = 0
        self._last_trained_at: float | None = None

        # Starvation alerting: logs WARNING at threshold 1, suppresses repeats,
        # and logs INFO on recovery
        self._starvation_alert = ThresholdAlert(
            "Model retraining",
            logger=logger,
            threshold=1,
            warning_format="%s is starved: %s (consecutive starved checks: %d)",
            recovery_format="%s recovered after %d consecutive starved checks",
        )

        # Lifecycle flags
        self._started: bool = False
        self._stopped: bool = False

    def stats(self) -> DetectorStats:
        """Return an immutable snapshot of service counters."""
        with self._lock:
            return DetectorStats(
                checks=self._checks,
                retrain_successes=self._retrain_successes,
                insufficient_data=self._insufficient_data,
                starved=self._starved,
                retrain_failures=self._retrain_guard.failures,
                scoring_failures=self._detector.scoring_failures,
                last_trained_at=self._last_trained_at,
            )

    def check(self) -> bool:
        """Execute one retraining check cycle.

        Public so tests and reports can invoke it directly without a scheduler.

        Returns:
            bool: True if a new model bundle was successfully trained and swapped in.
        """
        with self._lock:
            self._checks += 1

        trained_at = self._detector.trained_at
        due = (trained_at is None) or (
            self._clock.now() - trained_at >= self._settings.retrain_interval_s
        )
        if not due:
            return False

        # Run retraining through StepGuard
        ok, bundle = self._retrain_guard.run(self._retrainer.retrain)
        if not ok:
            # Retrain failed (ModelError, source error, etc.); keep old model
            return False

        if bundle is None:
            with self._lock:
                if trained_at is None:
                    # Cold start: insufficient clean data to train initial model
                    self._insufficient_data += 1
                else:
                    # Starvation: existing model exists, but select_training_samples leaves too few
                    self._starved += 1
            if trained_at is not None:
                self._starvation_alert.trigger("clean samples below min_train_samples")
            return False

        # Model fitted successfully -> recover starvation alert and swap into detector
        self._starvation_alert.recover()
        self._detector.swap_bundle(bundle)
        with self._lock:
            self._retrain_successes += 1
            self._last_trained_at = bundle.trained_at

        logger.info(
            "Retrained model on %d samples (lower=%.4f, upper=%.4f)",
            bundle.n_samples,
            bundle.lower,
            bundle.upper,
        )
        return True

    def start(self) -> None:
        """Start the scheduler with periodic retraining job.

        Raises:
            RuntimeError: If service is already started or has been stopped.
        """
        with self._lock:
            if self._stopped:
                msg = "service is stopped; create a new instance"
                raise RuntimeError(msg)
            if self._started:
                msg = "service is already started"
                raise RuntimeError(msg)
            self._started = True

        # Run check once synchronously first so restarted agents leave cold start immediately
        self.check()

        misfire = max(
            1,
            int(self._settings.retrain_check_interval_s * MISFIRE_GRACE_FRACTION),
        )

        self._scheduler.add_job(
            self.check,
            trigger="interval",
            seconds=self._settings.retrain_check_interval_s,
            id="detector-retrain",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
            misfire_grace_time=misfire,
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

    @property
    def running(self) -> bool:
        """Return True if service is currently active and not stopped."""
        with self._lock:
            return self._started and not self._stopped

    def __enter__(self) -> DetectorService:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.stop()
