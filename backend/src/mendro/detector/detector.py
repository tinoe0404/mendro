"""Detector combining model anomaly scoring, fixed limits, and incident tracking."""

import threading
from typing import Self

from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.model import score_to_level
from mendro.detector.ports import ModelError, Scorer
from mendro.detector.thresholds import Thresholds
from mendro.detector.tracker import IncidentTracker
from mendro.detector.types import (
    Detection,
    DetectionLevel,
    DetectionMode,
    DetectionSource,
)
from mendro.models import Sample


class Detector:
    """Core anomaly detector combining ML scoring, safety limits, and incident tracking.

    Thread Safety:
        Thread-safe. A threading.RLock protects the tracker, the scorer reference,
        scoring failure counters, and state inspection properties.
        Sample scoring via scorer.score_sample() is executed outside the lock so that
        inference latency does not block bundle swaps or state queries.
    """

    def __init__(
        self,
        limits: FixedLimits,
        tracker: IncidentTracker,
        scorer: Scorer | None = None,
    ) -> None:
        """Initialize Detector.

        Args:
            limits: Fixed policy threshold limits (safety hard floor).
            tracker: State machine tracking incident lifecycle events.
            scorer: Optional anomaly scorer. If None, detector operates in cold-start mode.
        """
        self._limits = limits
        self._tracker = tracker
        self._scorer = scorer
        self._lock = threading.RLock()
        self._scoring_failures = 0

    @classmethod
    def from_settings(
        cls,
        settings: DetectorSettings,
        limits: FixedLimits,
        scorer: Scorer | None = None,
    ) -> Self:
        """Construct a Detector from configuration settings and fixed limits.

        Args:
            settings: Detector settings controlling tracker persistence and gaps.
            limits: Fixed policy threshold limits.
            scorer: Optional initial anomaly scorer.

        Returns:
            Detector: Initialized detector instance.
        """
        tracker = IncidentTracker.from_settings(settings)
        return cls(limits=limits, tracker=tracker, scorer=scorer)

    def observe(self, sample: Sample) -> Detection:
        """Observe a single metric sample and return its evaluation.

        Evaluation Steps:
            a. Read the scorer reference under lock. Score outside the lock.
            b. Evaluate fixed limits hard floor: limit_level = limits.level(sample).
            c. If a scorer exists, compute anomaly score and model_level. If the scorer
               raises ModelError, degrade to cold-start for this sample, increment
               scoring_failures, and proceed. If no scorer exists, mode is COLD_START.
            d. Final level = max(model_level, limit_level). Source is NONE for NORMAL;
               LIMIT if limit_level >= model_level (limit wins ties); else MODEL.
            e. Rule D13: If sample.llm_running is True, return computed score with
               level NORMAL, source NONE, events (), and incident_open unchanged.
               The tracker is bypassed.
            f. Under lock: update tracker with evaluated level and sample timestamp.

        Args:
            sample: Metric sample to observe.

        Returns:
            Detection: Frozen detection record.
        """
        # Step a: Read scorer reference under lock
        with self._lock:
            scorer = self._scorer

        # Step b: Evaluate fixed limits hard floor
        limit_level = self._limits.level(sample)

        # Step c: Score sample outside lock
        score: float | None = None
        if scorer is not None:
            try:
                score = scorer.score_sample(sample)
                model_level = score_to_level(
                    score, scorer.thresholds.lower, scorer.thresholds.upper
                )
                mode = DetectionMode.MODEL
            except ModelError:
                with self._lock:
                    self._scoring_failures += 1
                score = None
                model_level = DetectionLevel.NORMAL
                mode = DetectionMode.COLD_START
        else:
            score = None
            model_level = DetectionLevel.NORMAL
            mode = DetectionMode.COLD_START

        # Step d: Combine model and fixed limit levels (hard floor)
        level = max(model_level, limit_level)
        if level == DetectionLevel.NORMAL:
            source = DetectionSource.NONE
        elif limit_level >= model_level:
            source = DetectionSource.LIMIT
        else:
            source = DetectionSource.MODEL

        # Step e: Rule D13 - llm_running bypasses incident tracker
        if sample.llm_running:
            with self._lock:
                incident_open = self._tracker.incident_open
            return Detection(
                timestamp=sample.timestamp,
                score=score,
                level=DetectionLevel.NORMAL,
                source=DetectionSource.NONE,
                mode=mode,
                events=(),
                incident_open=incident_open,
            )

        # Step f: Update tracker under lock
        with self._lock:
            events = self._tracker.update(level, sample.timestamp)
            incident_open = self._tracker.incident_open

        return Detection(
            timestamp=sample.timestamp,
            score=score,
            level=level,
            source=source,
            mode=mode,
            events=events,
            incident_open=incident_open,
        )

    def swap_bundle(self, scorer: Scorer) -> None:
        """Atomically swap the active anomaly scorer.

        Args:
            scorer: New anomaly scorer satisfying the Scorer protocol.
        """
        with self._lock:
            self._scorer = scorer

    @property
    def incident_open(self) -> bool:
        """Return True if an incident is currently open, False if idle."""
        with self._lock:
            return self._tracker.incident_open

    @property
    def incident_confirmed(self) -> bool:
        """Return True if an incident is confirmed (ready for planning), False otherwise."""
        with self._lock:
            return self._tracker.ready

    @property
    def mode(self) -> DetectionMode:
        """Return current detector mode: MODEL if scorer is active, else COLD_START."""
        with self._lock:
            return DetectionMode.MODEL if self._scorer is not None else DetectionMode.COLD_START

    @property
    def thresholds(self) -> Thresholds | None:
        """Return calibrated thresholds of the active scorer, or None in cold start."""
        with self._lock:
            return self._scorer.thresholds if self._scorer is not None else None

    @property
    def trained_at(self) -> float | None:
        """Return timestamp when active model was trained, or None in cold start."""
        with self._lock:
            return self._scorer.trained_at if self._scorer is not None else None

    @property
    def scoring_failures(self) -> int:
        """Return cumulative count of ModelError exceptions encountered during scoring."""
        with self._lock:
            return self._scoring_failures
