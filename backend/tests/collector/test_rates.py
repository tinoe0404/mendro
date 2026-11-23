"""Unit and property-based tests for DiskGrowthTracker and RateCalculator."""

import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mendro.collector.rates import (
    BITS_PER_BYTE,
    BITS_PER_KILOBIT,
    SECONDS_PER_MINUTE,
    DiskGrowthTracker,
    RateCalculator,
)

# ---------------------------------------------------------------------------
# DiskGrowthTracker Example-Based Tests
# ---------------------------------------------------------------------------


class TestDiskGrowthTrackerConstructor:
    def test_valid_construction(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        assert tracker.point_count == 0

    @pytest.mark.parametrize("bad_window", [0.0, -1.0, -60.0, float("nan"), float("inf")])
    def test_rejects_non_positive_or_non_finite_window(self, bad_window: float) -> None:
        with pytest.raises(ValueError, match="window_s must be a positive finite number"):
            DiskGrowthTracker(window_s=bad_window)

    @pytest.mark.parametrize("bad_min_points", [2, 1, 0, -5])
    def test_rejects_min_points_less_than_three(self, bad_min_points: int) -> None:
        with pytest.raises(ValueError, match="min_points must be at least 3"):
            DiskGrowthTracker(window_s=60.0, min_points=bad_min_points)


class TestDiskGrowthTrackerCalculations:
    def test_rising_disk_calculates_correct_slope(self) -> None:
        # disk 50.0 rising 0.1 per 5 s -> 0.02 pct/s -> 1.2 pct/min
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)

        assert tracker.update(0.0, 50.0) == 0.0
        assert tracker.point_count == 1

        assert tracker.update(5.0, 50.1) == 0.0
        assert tracker.point_count == 2

        rate = tracker.update(10.0, 50.2)
        assert tracker.point_count == 3
        assert math.isclose(rate, 1.2, rel_tol=1e-9)

        # 4th point maintains exact 1.2 pct/min slope
        rate2 = tracker.update(15.0, 50.3)
        assert tracker.point_count == 4
        assert math.isclose(rate2, 1.2, rel_tol=1e-9)

    def test_flat_disk_returns_zero(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        tracker.update(0.0, 50.0)
        tracker.update(5.0, 50.0)
        assert tracker.update(10.0, 50.0) == 0.0

    def test_falling_disk_returns_signed_negative_rate(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        tracker.update(0.0, 50.0)
        tracker.update(5.0, 49.9)
        rate = tracker.update(10.0, 49.8)
        assert math.isclose(rate, -1.2, rel_tol=1e-9)

    def test_window_eviction(self) -> None:
        # window is 30s. An outlier at t=0 would tilt slope if not evicted.
        tracker = DiskGrowthTracker(window_s=30.0, min_points=3)
        tracker.update(0.0, 10.0)  # old outlier
        tracker.update(20.0, 50.0)

        # Rate includes outlier at t=0 (window covers [25 - 30 = -5, 25], so t=0 is kept)
        rate_with_outlier = tracker.update(25.0, 50.0)
        assert rate_with_outlier > 0.0

        # Now advance to t=35.0 (cutoff is 35 - 30 = 5, t=0 is evicted)
        # Remaining points: t=20 (50.0), t=25 (50.0), t=35 (50.0) -> flat line
        rate_evicted = tracker.update(35.0, 50.0)
        assert rate_evicted == 0.0
        assert tracker.point_count == 3

    def test_discontinuity_resets_tracker(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        tracker.update(0.0, 50.0)
        tracker.update(5.0, 50.1)
        tracker.update(10.0, 50.2)
        assert tracker.point_count == 3

        # Discontinuity: clock goes backwards
        assert tracker.update(8.0, 50.0) == 0.0
        assert tracker.point_count == 1

        # Resumes tracking from new baseline
        assert tracker.update(13.0, 50.1) == 0.0
        assert tracker.point_count == 2
        rate = tracker.update(18.0, 50.2)
        assert tracker.point_count == 3
        assert math.isclose(rate, 1.2, rel_tol=1e-9)

        # Discontinuity: equal timestamp
        assert tracker.update(18.0, 50.5) == 0.0
        assert tracker.point_count == 1

    @pytest.mark.parametrize("bad_val", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_inputs_without_modifying_state(self, bad_val: float) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        tracker.update(0.0, 50.0)
        tracker.update(5.0, 50.1)
        assert tracker.point_count == 2

        with pytest.raises(ValueError, match="timestamp and disk_pct must be finite numbers"):
            tracker.update(bad_val, 50.2)
        assert tracker.point_count == 2

        with pytest.raises(ValueError, match="timestamp and disk_pct must be finite numbers"):
            tracker.update(10.0, bad_val)
        assert tracker.point_count == 2

        # State was intact, valid 3rd update succeeds
        rate = tracker.update(10.0, 50.2)
        assert tracker.point_count == 3
        assert math.isclose(rate, 1.2, rel_tol=1e-9)

    def test_zero_time_variance_returns_zero(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        # With subnormal differences, t1 < t2 < t3 so discontinuity doesn't trigger,
        # but time variance underflows to 0.0 in float64 arithmetic.
        tracker.update(1e-165, 10.0)
        tracker.update(2e-165, 20.0)
        rate = tracker.update(3e-165, 30.0)
        assert rate == 0.0

    def test_slope_overflow_returns_zero(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        # Non-zero variance with extreme values causes slope to overflow to infinity
        tracker.update(1e-100, 0.0)
        tracker.update(2e-100, 1e300)
        rate = tracker.update(3e-100, 2e300)
        assert rate == 0.0

    def test_reset_clears_state(self) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        tracker.update(0.0, 50.0)
        tracker.update(5.0, 50.1)
        tracker.update(10.0, 50.2)
        assert tracker.point_count == 3

        tracker.reset()
        assert tracker.point_count == 0
        assert tracker.update(0.0, 50.0) == 0.0
        assert tracker.point_count == 1


# ---------------------------------------------------------------------------
# RateCalculator Example-Based Tests
# ---------------------------------------------------------------------------


class TestRateCalculator:
    def test_exact_throughput_calculation(self) -> None:
        calc = RateCalculator()
        # First update establishes baseline
        assert calc.update(0.0, 0) == 0.0

        # 1,250,000 bytes over 10s: 1_250_000 * 8 / 1000 / 10 = 1000.0 kbps
        rate = calc.update(10.0, 1_250_000)
        assert rate == 1000.0

    def test_first_update_returns_zero(self) -> None:
        calc = RateCalculator()
        assert calc.update(100.0, 5000) == 0.0

    def test_counter_reset_rebaselines(self) -> None:
        calc = RateCalculator()
        calc.update(0.0, 1_000_000)
        calc.update(10.0, 2_250_000)  # 1_250_000 delta -> 1000 kbps

        # Counter reset: total bytes drops to 100,000
        assert calc.update(20.0, 100_000) == 0.0

        # Next update measures from 100,000
        rate = calc.update(30.0, 1_350_000)  # delta 1_250_000 over 10s
        assert rate == 1000.0

    def test_delta_seconds_zero_or_negative_rebaselines(self) -> None:
        calc = RateCalculator()
        calc.update(10.0, 1000)

        # dt == 0
        assert calc.update(10.0, 2000) == 0.0

        # dt < 0
        assert calc.update(5.0, 3000) == 0.0

        # Next normal update works from (5.0, 3000)
        rate = calc.update(15.0, 1_253_000)  # delta 1_250_000 over 10s
        assert rate == 1000.0

    def test_long_gap_averages_rate(self) -> None:
        calc = RateCalculator()
        calc.update(0.0, 0)
        # 1 hour = 3600s gap: rate is averaged over 3600s
        rate = calc.update(3600.0, 1_250_000)
        expected = (1_250_000 * BITS_PER_BYTE / BITS_PER_KILOBIT) / 3600.0
        assert math.isclose(rate, expected, rel_tol=1e-9)

    def test_rejects_negative_bytes_without_corrupting_state(self) -> None:
        calc = RateCalculator()
        calc.update(0.0, 100)

        with pytest.raises(ValueError, match="total_bytes must be non-negative"):
            calc.update(10.0, -5)

        # State intact: next valid call uses baseline (0.0, 100)
        rate = calc.update(10.0, 1_250_100)
        assert rate == 1000.0

    @pytest.mark.parametrize("bad_ts", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_timestamp_without_corrupting_state(self, bad_ts: float) -> None:
        calc = RateCalculator()
        calc.update(0.0, 100)

        with pytest.raises(ValueError, match="timestamp must be a finite number"):
            calc.update(bad_ts, 500)

        rate = calc.update(10.0, 1_250_100)
        assert rate == 1000.0

    def test_rate_overflow_returns_zero(self) -> None:
        calc = RateCalculator()
        calc.update(0.0, 100)
        # Subnormal delta_seconds > 0 causes throughput division
        # to evaluate to inf, returning 0.0 safely
        rate = calc.update(1e-320, 200)
        assert rate == 0.0

    def test_reset_clears_baseline(self) -> None:
        calc = RateCalculator()
        calc.update(0.0, 0)
        calc.update(10.0, 1_250_000)
        calc.reset()

        # After reset, first update returns 0.0 and establishes new baseline
        assert calc.update(50.0, 1000) == 0.0
        assert calc.update(60.0, 1_251_000) == 1000.0


# ---------------------------------------------------------------------------
# Property-Based Tests (Hypothesis)
# ---------------------------------------------------------------------------


class TestRateCalculatorsProperties:
    @settings(derandomize=True, deadline=None)
    @given(
        start_disk=st.floats(min_value=0.0, max_value=80.0, allow_nan=False, allow_infinity=False),
        ramp_pct_per_min=st.floats(
            min_value=0.01,
            max_value=10.0,
            allow_nan=False,
            allow_infinity=False,
        ),
        interval_s=st.floats(min_value=1.0, max_value=10.0, allow_nan=False, allow_infinity=False),
        n_points=st.integers(min_value=3, max_value=8),
    )
    def test_linear_ramp_matches_expected_slope(
        self,
        start_disk: float,
        ramp_pct_per_min: float,
        interval_s: float,
        n_points: int,
    ) -> None:
        # Window size is large enough to contain all generated points
        window_s = (n_points + 2) * interval_s
        tracker = DiskGrowthTracker(window_s=window_s, min_points=3)
        pct_per_second = ramp_pct_per_min / SECONDS_PER_MINUTE

        final_rate = 0.0
        for i in range(n_points):
            t = i * interval_s
            disk = start_disk + (i * interval_s * pct_per_second)
            final_rate = tracker.update(t, disk)

        # Tolerance justification: Floating point centered least-squares linear regression on
        # exact arithmetic slopes has relative error bounded within ~1e-12 on 64-bit IEEE 754.
        # We test against 1e-6 which is well above machine precision yet tight enough to catch
        # any formula or scale errors.
        assert math.isclose(final_rate, ramp_pct_per_min, rel_tol=1e-6)

    @settings(derandomize=True, deadline=None)
    @given(
        timestamps=st.lists(
            st.floats(min_value=0.0, max_value=1e6, allow_nan=False, allow_infinity=False),
            min_size=3,
            max_size=30,
            unique=True,
        ).map(sorted),
        disk_values=st.lists(
            st.floats(min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
            min_size=3,
            max_size=30,
        ),
    )
    def test_growth_result_always_finite(
        self, timestamps: list[float], disk_values: list[float]
    ) -> None:
        tracker = DiskGrowthTracker(window_s=60.0, min_points=3)
        count = min(len(timestamps), len(disk_values))
        for i in range(count):
            rate = tracker.update(timestamps[i], disk_values[i])
            assert math.isfinite(rate)

    @settings(derandomize=True, deadline=None)
    @given(
        readings=st.lists(
            st.tuples(
                st.floats(min_value=0.0, max_value=1e6, allow_nan=False, allow_infinity=False),
                st.integers(min_value=0, max_value=2**48),
            ),
            min_size=1,
            max_size=30,
        )
    )
    def test_rate_calculator_always_finite_and_non_negative(
        self, readings: list[tuple[float, int]]
    ) -> None:
        calc = RateCalculator()
        for ts, bytes_count in readings:
            rate = calc.update(ts, bytes_count)
            assert math.isfinite(rate)
            assert rate >= 0.0

    @settings(derandomize=True, deadline=None)
    @given(
        intervals=st.lists(
            st.floats(min_value=0.01, max_value=10.0, allow_nan=False, allow_infinity=False),
            min_size=2,
            max_size=10,
        ),
        disk_values=st.lists(
            st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
            min_size=3,
            max_size=11,
        ),
        start_ts=st.floats(min_value=100.0, max_value=1e4, allow_nan=False, allow_infinity=False),
        offset=st.floats(min_value=-50.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    )
    def test_growth_time_shift_invariance(
        self,
        intervals: list[float],
        disk_values: list[float],
        start_ts: float,
        offset: float,
    ) -> None:
        # Time-shift invariance: shifting all timestamps by a constant
        # offset C must yield identical slopes.
        # Construct strictly increasing timestamps with minimum
        # step >= 0.01s to avoid floating-point rounding collapse.
        timestamps = [start_ts]
        for dt in intervals:
            timestamps.append(timestamps[-1] + dt)

        n = min(len(timestamps), len(disk_values))
        tracker_orig = DiskGrowthTracker(window_s=60.0, min_points=3)
        tracker_shifted = DiskGrowthTracker(window_s=60.0, min_points=3)

        rates_orig = [tracker_orig.update(timestamps[i], disk_values[i]) for i in range(n)]
        rates_shifted = [
            tracker_shifted.update(timestamps[i] + offset, disk_values[i]) for i in range(n)
        ]

        for r1, r2 in zip(rates_orig, rates_shifted, strict=True):
            assert math.isclose(r1, r2, abs_tol=1e-8)
