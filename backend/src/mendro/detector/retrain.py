"""Training sample selection and model retraining logic.

Pure selection logic excludes flagged incident samples and a pre-incident safety margin
to prevent learning developing faults as normal behaviour. Retrainer queries historical
samples from TrainingSource and fits new ModelBundles.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from mendro.config.settings import DetectorSettings
from mendro.detector.model import ModelBundle, fit_bundle
from mendro.detector.ports import ModelError, TrainingSource
from mendro.models import Sample
from mendro.models.clock import Clock

__all__ = ["Retrainer", "select_training_samples"]


def select_training_samples(samples: Sequence[Sample], margin_s: float) -> list[Sample]:
    """Select clean training samples from an ordered sample stream.

    The single place in memory that decides which stored samples may be used for
    model training. Applies two exclusion rules:
      (a) Drops every sample with during_incident=True or llm_running=True.
      (b) Drops every unflagged sample whose timestamp falls in the interval
          [run_start - margin_s, run_start) for any during_incident run. The lead-in
          boundary is inclusive at run_start - margin_s.

    Args:
        samples: Sequence of MetricSample records in chronological order.
        margin_s: Safety margin in seconds excluded prior to each incident onset.

    Returns:
        list[Sample]: Chronologically ordered list of selected clean samples.

    Raises:
        ValueError: If margin_s is negative or non-finite, or if sample timestamps
            are non-finite or not in non-decreasing order.
    """
    if not math.isfinite(margin_s) or margin_s < 0.0:
        raise ValueError("margin_s must be finite and non-negative")

    if not samples:
        return []

    # Validate timestamps and collect incident run start times in one linear pass
    run_starts: list[float] = []
    in_run = False
    prev_ts: float | None = None

    for s in samples:
        ts = s.timestamp
        if not math.isfinite(ts):
            raise ValueError("sample timestamp must be finite")
        if prev_ts is not None and ts < prev_ts:
            raise ValueError("sample timestamps must be non-decreasing")
        prev_ts = ts

        if s.during_incident:
            if not in_run:
                run_starts.append(ts)
                in_run = True
        else:
            in_run = False

    # Two-pointer linear sweep to filter out flagged and margin samples
    selected: list[Sample] = []
    run_idx = 0
    n_runs = len(run_starts)

    for s in samples:
        # Rule (a): drop flagged samples
        if s.during_incident or s.llm_running:
            continue

        ts = s.timestamp
        # Advance pointer to the first run with run_start > ts
        while run_idx < n_runs and run_starts[run_idx] <= ts:
            run_idx += 1

        # Rule (b): check if within lead-in margin [run_start - margin_s, run_start)
        if run_idx < n_runs:
            next_run_start = run_starts[run_idx]
            if next_run_start - margin_s <= ts < next_run_start:
                continue

        selected.append(s)

    return selected


class Retrainer:
    """Fits new model bundles from training samples retrieved from a TrainingSource."""

    def __init__(self, source: TrainingSource, settings: DetectorSettings, clock: Clock) -> None:
        self._source = source
        self._settings = settings
        self._clock = clock

    def retrain(self) -> ModelBundle | None:
        """Fetch historical samples, filter clean samples, and train a new bundle.

        Returns:
            ModelBundle on success, or None if fewer than min_train_samples clean samples exist.

        Raises:
            ModelError: If model training fails (e.g. constant/degenerate data).
        """
        now = self._clock.now()
        since = now - self._settings.train_window_s
        samples = self._source.training_window(since, exclude_flagged=False)
        selected = select_training_samples(samples, self._settings.exclusion_margin_s)

        if len(selected) < self._settings.min_train_samples:
            return None

        try:
            return fit_bundle(selected, self._settings, trained_at=now)
        except ValueError as exc:
            raise ModelError(str(exc)) from exc

