"""Threshold calculation and validation for anomaly scores."""

import math
from collections.abc import Sequence

import numpy as np
from pydantic import BaseModel, ConfigDict, model_validator


class Thresholds(BaseModel):
    """Frozen pair of calibrated lower and upper anomaly score thresholds."""

    model_config = ConfigDict(frozen=True)

    lower: float
    upper: float

    @model_validator(mode="after")
    def validate_thresholds(self) -> "Thresholds":
        if not math.isfinite(self.lower) or not math.isfinite(self.upper):
            raise ValueError("thresholds must be finite numbers")
        if self.upper <= self.lower:
            raise ValueError(
                f"upper ({self.upper}) must be strictly greater than lower ({self.lower})"
            )
        return self


def calculate_thresholds(
    scores: Sequence[float] | np.ndarray,
    lower_pct: float,
    upper_pct: float,
) -> tuple[float, float]:
    """Calculate lower and upper anomaly score thresholds from training scores.

    Computes percentiles using linear interpolation (numpy default).
    Enforces that:
    - percentiles are finite and in valid ranges (0 < lower_pct < upper_pct < 100)
    - scores is non-empty and contains finite values
    - calculated lower and upper thresholds are finite
    - upper threshold is strictly greater than lower threshold (upper > lower)

    Args:
        scores: Sequence or 1D array of anomaly scores.
        lower_pct: Lower threshold percentile (e.g. 99.0).
        upper_pct: Upper threshold percentile (e.g. 99.9).

    Returns:
        tuple[float, float]: (lower_threshold, upper_threshold)

    Raises:
        ValueError: If percentiles are invalid, scores is empty or non-finite,
            or upper <= lower.
    """
    if not math.isfinite(lower_pct) or not math.isfinite(upper_pct):
        raise ValueError("percentiles must be finite numbers")
    if lower_pct <= 0.0:
        raise ValueError("lower_pct must be strictly greater than 0")
    if upper_pct >= 100.0:
        raise ValueError("upper_pct must be strictly less than 100")
    if lower_pct >= upper_pct:
        msg = f"lower_pct must be strictly less than upper_pct: got {lower_pct=}, {upper_pct=}"
        raise ValueError(msg)

    if len(scores) == 0:
        raise ValueError("scores must not be empty")

    scores_arr = np.asarray(scores, dtype=np.float64)
    if not np.all(np.isfinite(scores_arr)):
        raise ValueError("scores must be finite numbers")

    lower = float(np.percentile(scores_arr, lower_pct))
    upper = float(np.percentile(scores_arr, upper_pct))

    if not math.isfinite(lower) or not math.isfinite(upper):
        raise ValueError("Calculated thresholds must be finite numbers")

    if upper <= lower:
        raise ValueError(
            f"Upper threshold ({upper}) must be strictly greater than lower threshold ({lower})"
        )

    return lower, upper
