"""Tests for LoadProfile validation."""

from __future__ import annotations

import pytest

from testbed.load.profile import LoadProfile


class TestLoadProfileDefaults:
    """Test that default profile is valid."""

    def test_default_profile_constructs(self) -> None:
        p = LoadProfile()
        assert p.seed == 42
        assert p.base_rps == 5.0
        assert p.max_requests_per_step == 50

    def test_profile_is_frozen(self) -> None:
        p = LoadProfile()
        with pytest.raises(AttributeError):
            p.seed = 99  # type: ignore[misc]


class TestLoadProfileValidation:
    """Test boundary validation."""

    def test_negative_base_rps_rejected(self) -> None:
        with pytest.raises(ValueError, match="base_rps"):
            LoadProfile(base_rps=-1.0)

    def test_zero_base_rps_accepted(self) -> None:
        p = LoadProfile(base_rps=0.0)
        assert p.base_rps == 0.0

    def test_negative_cycle_period_rejected(self) -> None:
        with pytest.raises(ValueError, match="cycle_period_s"):
            LoadProfile(cycle_period_s=-10.0)

    def test_zero_cycle_period_rejected(self) -> None:
        with pytest.raises(ValueError, match="cycle_period_s"):
            LoadProfile(cycle_period_s=0.0)

    def test_amplitude_below_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="cycle_amplitude"):
            LoadProfile(cycle_amplitude=-0.1)

    def test_amplitude_above_one_rejected(self) -> None:
        with pytest.raises(ValueError, match="cycle_amplitude"):
            LoadProfile(cycle_amplitude=1.1)

    def test_amplitude_zero_accepted(self) -> None:
        p = LoadProfile(cycle_amplitude=0.0)
        assert p.cycle_amplitude == 0.0

    def test_amplitude_one_accepted(self) -> None:
        p = LoadProfile(cycle_amplitude=1.0)
        assert p.cycle_amplitude == 1.0

    def test_negative_burst_probability_rejected(self) -> None:
        with pytest.raises(ValueError, match="burst_probability_per_min"):
            LoadProfile(burst_probability_per_min=-0.5)

    def test_negative_burst_multiplier_rejected(self) -> None:
        with pytest.raises(ValueError, match="burst_multiplier"):
            LoadProfile(burst_multiplier=-1.0)

    def test_negative_burst_duration_rejected(self) -> None:
        with pytest.raises(ValueError, match="burst_duration_s"):
            LoadProfile(burst_duration_s=-1.0)

    def test_max_requests_per_step_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_requests_per_step"):
            LoadProfile(max_requests_per_step=0)

    def test_max_requests_per_step_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="max_requests_per_step"):
            LoadProfile(max_requests_per_step=-5)

    def test_max_requests_per_step_one_accepted(self) -> None:
        p = LoadProfile(max_requests_per_step=1)
        assert p.max_requests_per_step == 1

    def test_zero_sum_weights_rejected(self) -> None:
        with pytest.raises(ValueError, match="weights must sum"):
            LoadProfile(
                weight_read=0,
                weight_write=0,
                weight_sale=0,
                weight_export=0,
                weight_report=0,
            )

    def test_negative_weight_rejected(self) -> None:
        with pytest.raises(ValueError, match="weight_read"):
            LoadProfile(weight_read=-1.0)

    def test_negative_export_per_min_rejected(self) -> None:
        with pytest.raises(ValueError, match="export_per_min"):
            LoadProfile(export_per_min=-1.0)

    def test_report_unique_fraction_below_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="report_unique_fraction"):
            LoadProfile(report_unique_fraction=-0.1)

    def test_report_unique_fraction_above_one_rejected(self) -> None:
        with pytest.raises(ValueError, match="report_unique_fraction"):
            LoadProfile(report_unique_fraction=1.1)
