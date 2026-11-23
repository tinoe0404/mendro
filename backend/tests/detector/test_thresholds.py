"""Tests for percentile threshold calculation in mendro.detector.thresholds."""

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mendro.detector.thresholds import calculate_thresholds


class TestCalculateThresholdsValid:
    def test_exact_linear_percentiles(self) -> None:
        # Array of 1001 points from 0.0 to 100.0 (step 0.1)
        scores = np.linspace(0.0, 100.0, 1001)
        lower, upper = calculate_thresholds(scores, lower_pct=99.0, upper_pct=99.9)

        assert isinstance(lower, float)
        assert isinstance(upper, float)
        assert lower == pytest.approx(99.0, abs=1e-5)
        assert upper == pytest.approx(99.9, abs=1e-5)
        assert upper > lower

    def test_accepts_python_list(self) -> None:
        scores_list = [float(i) for i in range(1000)]
        scores_arr = np.array(scores_list, dtype=np.float64)

        res_list = calculate_thresholds(scores_list, lower_pct=95.0, upper_pct=99.0)
        res_arr = calculate_thresholds(scores_arr, lower_pct=95.0, upper_pct=99.0)

        assert res_list == res_arr

    def test_custom_percentiles(self) -> None:
        scores = np.linspace(-10.0, 10.0, 501)
        lower, upper = calculate_thresholds(scores, lower_pct=50.0, upper_pct=75.0)

        assert lower == pytest.approx(0.0, abs=1e-4)
        assert upper == pytest.approx(5.0, abs=1e-4)
        assert upper > lower


class TestCalculateThresholdsValidation:
    def test_rejects_empty_scores(self) -> None:
        with pytest.raises(ValueError, match="scores must not be empty"):
            calculate_thresholds([], lower_pct=99.0, upper_pct=99.9)

        with pytest.raises(ValueError, match="scores must not be empty"):
            calculate_thresholds(np.array([], dtype=np.float64), lower_pct=99.0, upper_pct=99.9)

    @pytest.mark.parametrize("bad_val", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_scores(self, bad_val: float) -> None:
        scores = [1.0, 2.0, bad_val, 4.0]
        with pytest.raises(ValueError, match="scores must be finite numbers"):
            calculate_thresholds(scores, lower_pct=50.0, upper_pct=75.0)

    @pytest.mark.parametrize("bad_lower", [0.0, -1.0, -50.0])
    def test_rejects_lower_percentile_too_small(self, bad_lower: float) -> None:
        with pytest.raises(ValueError, match="lower_pct must be strictly greater than 0"):
            calculate_thresholds([1.0, 2.0, 3.0], lower_pct=bad_lower, upper_pct=99.0)

    @pytest.mark.parametrize("bad_upper", [100.0, 101.0, 150.0])
    def test_rejects_upper_percentile_too_large(self, bad_upper: float) -> None:
        with pytest.raises(ValueError, match="upper_pct must be strictly less than 100"):
            calculate_thresholds([1.0, 2.0, 3.0], lower_pct=90.0, upper_pct=bad_upper)

    @pytest.mark.parametrize(
        ("lower_pct", "upper_pct"),
        [
            (99.0, 99.0),
            (99.5, 99.0),
            (50.0, 40.0),
        ],
    )
    def test_rejects_lower_not_strictly_less_than_upper(
        self, lower_pct: float, upper_pct: float
    ) -> None:
        with pytest.raises(ValueError, match="lower_pct must be strictly less than upper_pct"):
            calculate_thresholds([1.0, 2.0, 3.0], lower_pct=lower_pct, upper_pct=upper_pct)

    @pytest.mark.parametrize(
        ("lower_pct", "upper_pct"),
        [
            (float("nan"), 99.0),
            (99.0, float("nan")),
            (float("-inf"), 99.0),
            (99.0, float("inf")),
        ],
    )
    def test_rejects_non_finite_percentiles(self, lower_pct: float, upper_pct: float) -> None:
        with pytest.raises(ValueError, match="percentiles must be finite numbers"):
            calculate_thresholds([1.0, 2.0, 3.0], lower_pct=lower_pct, upper_pct=upper_pct)

    def test_rejects_constant_scores_upper_not_greater_than_lower(self) -> None:
        # If all scores are identical, 99th and 99.9th percentiles are identical
        scores = [42.0] * 1000
        with pytest.raises(
            ValueError, match="Upper threshold .* must be strictly greater than lower threshold"
        ):
            calculate_thresholds(scores, lower_pct=99.0, upper_pct=99.9)

    def test_rejects_non_finite_calculated_thresholds(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(np, "percentile", lambda *args, **kwargs: float("nan"))
        with pytest.raises(ValueError, match="Calculated thresholds must be finite numbers"):
            calculate_thresholds([1.0, 2.0, 3.0], lower_pct=50.0, upper_pct=75.0)


class TestCalculateThresholdsProperty:
    @settings(derandomize=True, deadline=None)
    @given(
        n=st.integers(min_value=100, max_value=500),
        p_lower=st.floats(min_value=1.0, max_value=90.0),
        p_gap=st.floats(min_value=1.0, max_value=8.0),
    )
    def test_property_strictly_increasing_scores(
        self, n: int, p_lower: float, p_gap: float
    ) -> None:
        p_upper = min(99.9, p_lower + p_gap)
        # Generate strictly increasing array
        scores = np.arange(n, dtype=np.float64) * 0.1
        lower, upper = calculate_thresholds(scores, lower_pct=p_lower, upper_pct=p_upper)

        assert math.isfinite(lower)
        assert math.isfinite(upper)
        assert upper > lower
