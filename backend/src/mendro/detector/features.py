"""Feature extraction and array conversions for the anomaly detector."""

import math
from collections.abc import Sequence

import numpy as np

from mendro.models import Sample

FEATURE_NAMES: tuple[str, ...] = (
    "cpu_pct",
    "ram_pct",
    "disk_pct",
    "disk_growth_pct_per_min",
    "net_kbps",
)


def to_features(sample: Sample) -> tuple[float, ...]:
    """Extract ordered metric features from a sample.

    Args:
        sample: Metric sample to extract features from.

    Returns:
        tuple[float, ...]: 5-element tuple of features matching FEATURE_NAMES order.

    Raises:
        ValueError: If any extracted metric feature is non-finite.
    """
    values: list[float] = []
    for name in FEATURE_NAMES:
        val = getattr(sample, name)
        if not math.isfinite(val):
            raise ValueError(f"Non-finite value for feature '{name}': {val}")
        values.append(float(val))
    return tuple(values)


def to_matrix(samples: Sequence[Sample]) -> np.ndarray:
    """Stack metric features from a sequence of samples into a 2D numpy array.

    Args:
        samples: Sequence of metric samples.

    Returns:
        np.ndarray: 2D array of shape (len(samples), 5) with float64 dtype.
            Returns shape (0, 5) if samples is empty.
    """
    if not samples:
        return np.empty((0, len(FEATURE_NAMES)), dtype=np.float64)
    return np.array([to_features(s) for s in samples], dtype=np.float64)
