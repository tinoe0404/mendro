"""IsolationForest model fitting, scoring, and level evaluation."""

import math
import time
from collections.abc import Sequence
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, model_validator
from sklearn.ensemble import (  # type: ignore[import-untyped]  # scikit-learn has no py.typed marker
    IsolationForest,
)

from mendro.config.settings import DetectorSettings
from mendro.detector.features import to_features, to_matrix
from mendro.detector.limits import FixedLimits
from mendro.detector.thresholds import Thresholds, calculate_thresholds
from mendro.detector.types import DetectionLevel, DetectionSource
from mendro.models import Sample
from mendro.models.clock import Clock


class ModelBundle(BaseModel):
    """Frozen trained IsolationForest model bundle and calibrated thresholds.

    The forest object is opaque: no scikit-learn type appears in any public
    signature outside model.py.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    forest: Any
    lower: float
    upper: float
    trained_at: float
    n_samples: int

    @model_validator(mode="after")
    def validate_bundle(self) -> "ModelBundle":
        """Validate thresholds, sample counts, and timestamps."""
        if self.forest is None:
            raise ValueError("forest must not be None")
        if not math.isfinite(self.lower) or not math.isfinite(self.upper):
            raise ValueError("lower and upper thresholds must be finite numbers")
        if self.upper <= self.lower:
            raise ValueError(
                f"upper ({self.upper}) must be strictly greater than lower ({self.lower})"
            )
        if not math.isfinite(self.trained_at):
            raise ValueError("trained_at must be a finite timestamp")
        if self.n_samples < 1:
            raise ValueError("n_samples must be at least 1")
        return self

    @property
    def thresholds(self) -> Thresholds:
        """Return calibrated lower and upper anomaly thresholds."""
        return Thresholds(lower=self.lower, upper=self.upper)

    def score_sample(self, sample: Sample) -> float:
        """Score a single sample using this bundle."""
        return score_sample(self, sample)

    def sample_to_level(
        self,
        sample: Sample,
        limits: FixedLimits,
        score: float | None = None,
    ) -> tuple[DetectionLevel, DetectionSource]:
        """Evaluate detection level and source for a sample using this bundle."""
        return sample_to_level(self, sample, limits, score=score)


def score_to_level(score: float, lower: float, upper: float) -> DetectionLevel:
    """Map a continuous anomaly score to a DetectionLevel using strict thresholds.

    Args:
        score: Continuous anomaly score.
        lower: Lower threshold (score > lower yields LOWER).
        upper: Upper threshold (score > upper yields UPPER).

    Returns:
        DetectionLevel: UPPER, LOWER, or NORMAL.
    """
    if score > upper:
        return DetectionLevel.UPPER
    if score > lower:
        return DetectionLevel.LOWER
    return DetectionLevel.NORMAL


def score_sample(bundle: ModelBundle, sample: Sample) -> float:
    """Score a single metric sample with the IsolationForest bundle.

    Returns the negated decision function value (-decision_function(X)).
    Higher scores indicate more anomalous readings.

    Args:
        bundle: Trained model bundle.
        sample: Metric sample to score.

    Returns:
        float: Continuous anomaly score.
    """
    x = np.array([to_features(sample)], dtype=np.float64)
    raw_score = -bundle.forest.decision_function(x)[0]
    return float(raw_score)


def score_samples(bundle: ModelBundle, samples: Sequence[Sample]) -> np.ndarray:
    """Score a sequence of metric samples in vectorised form.

    Args:
        bundle: Trained model bundle.
        samples: Sequence of metric samples.

    Returns:
        np.ndarray: 1D array of anomaly scores of shape (len(samples),).
    """
    if not samples:
        return np.empty((0,), dtype=np.float64)
    matrix = to_matrix(samples)
    scores = -bundle.forest.decision_function(matrix)
    return np.asarray(scores, dtype=np.float64)


def sample_to_level(
    bundle: ModelBundle,
    sample: Sample,
    limits: FixedLimits,
    score: float | None = None,
) -> tuple[DetectionLevel, DetectionSource]:
    """Evaluate detection level and deciding source for a sample.

    Enforces the policy hard floor: level = max(model_level, limit_level).
    If limit breaches fixed limits, limit_level is UPPER.
    Ties between model and limit at UPPER are broken in favor of LIMIT.

    Args:
        bundle: Trained model bundle.
        sample: Metric sample to evaluate.
        limits: Fixed policy threshold limits.
        score: Optional precomputed anomaly score. If None, computes score.

    Returns:
        tuple[DetectionLevel, DetectionSource]: Evaluated level and deciding source.
    """
    if score is None:
        score = score_sample(bundle, sample)

    model_level = score_to_level(score, bundle.lower, bundle.upper)
    limit_level = limits.level(sample)

    level = max(model_level, limit_level)

    if level == DetectionLevel.NORMAL:
        source = DetectionSource.NONE
    elif limit_level >= model_level:
        # LIMIT wins ties (e.g. both UPPER -> LIMIT)
        source = DetectionSource.LIMIT
    else:
        source = DetectionSource.MODEL

    return level, source


def fit_bundle(
    samples: Sequence[Sample],
    settings: DetectorSettings,
    trained_at: float | None = None,
    clock: Clock | None = None,
) -> ModelBundle:
    """Train an IsolationForest bundle on a baseline sample sequence.

    Args:
        samples: Training metric samples (must have at least min_train_samples).
        settings: Detector settings controlling estimators, seed, percentiles.
        trained_at: Optional explicit timestamp for model creation time.
        clock: Optional Clock source to read current timestamp if trained_at is None.

    Returns:
        ModelBundle: Frozen validated bundle with trained forest and thresholds.

    Raises:
        ValueError: If sample count is less than min_train_samples, features
            are constant, or calculated thresholds are invalid.
    """
    if len(samples) < settings.min_train_samples:
        raise ValueError(
            f"Insufficient training samples: got {len(samples)}, "
            f"require at least {settings.min_train_samples}"
        )

    matrix = to_matrix(samples)
    # Check for constant features across the dataset
    if np.all(np.ptp(matrix, axis=0) == 0.0):
        raise ValueError("Cannot train model on constant-feature dataset")

    forest = IsolationForest(
        n_estimators=settings.n_estimators,
        random_state=settings.seed,
        n_jobs=1,
        contamination="auto",
    )
    forest.fit(matrix)

    train_scores = -forest.decision_function(matrix)
    lower, upper = calculate_thresholds(
        train_scores,
        lower_pct=settings.lower_percentile,
        upper_pct=settings.upper_percentile,
    )

    if trained_at is not None:
        ts = float(trained_at)
    elif clock is not None:
        ts = float(clock.now())
    else:
        ts = time.time()

    return ModelBundle(
        forest=forest,
        lower=lower,
        upper=upper,
        trained_at=ts,
        n_samples=len(samples),
    )
