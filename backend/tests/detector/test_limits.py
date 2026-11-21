"""Tests for FixedLimits in backend/src/mendro/detector/limits.py."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from mendro.collector.fakes import make_sample
from mendro.detector.limits import FixedLimits
from mendro.detector.types import DetectionLevel


class TestFixedLimits:
    def test_from_thresholds_policy_values(self) -> None:
        thresholds = {
            "cpu_pct": 90.0,
            "ram_pct": 90.0,
            "disk_pct": 90.0,
            "disk_growth_pct_per_min": 2.0,
        }
        limits = FixedLimits.from_thresholds(thresholds)
        assert limits.cpu_pct == 90.0
        assert limits.ram_pct == 90.0
        assert limits.disk_pct == 90.0
        assert limits.disk_growth_pct_per_min == 2.0

    def test_from_thresholds_missing_keys(self) -> None:
        thresholds = {
            "cpu_pct": 90.0,
            "ram_pct": 90.0,
        }
        with pytest.raises(ValueError, match="Missing threshold keys:.*disk_pct"):
            FixedLimits.from_thresholds(thresholds)

    def test_from_thresholds_unknown_keys(self) -> None:
        thresholds = {
            "cpu_pct": 90.0,
            "ram_pct": 90.0,
            "disk_pct": 90.0,
            "disk_growth_pct_per_min": 2.0,
            "unknown_metric": 50.0,
        }
        with pytest.raises(ValueError, match="Unknown threshold keys:.*unknown_metric"):
            FixedLimits.from_thresholds(thresholds)

    @pytest.mark.parametrize(
        ("metric", "bad_val"),
        [
            ("cpu_pct", 0.0),
            ("cpu_pct", -1.0),
            ("cpu_pct", float("nan")),
            ("ram_pct", 0.0),
            ("ram_pct", -5.0),
            ("disk_pct", 0.0),
            ("disk_pct", float("inf")),
            ("disk_growth_pct_per_min", 0.0),
            ("disk_growth_pct_per_min", -2.0),
            ("disk_growth_pct_per_min", float("nan")),
        ],
    )
    def test_rejects_invalid_limits(self, metric: str, bad_val: float) -> None:
        valid = {
            "cpu_pct": 90.0,
            "ram_pct": 90.0,
            "disk_pct": 90.0,
            "disk_growth_pct_per_min": 2.0,
        }
        valid[metric] = bad_val
        with pytest.raises(
            (ValueError, ValidationError), match=f"{metric} must be a finite positive number"
        ):
            FixedLimits.from_thresholds(valid)

    @pytest.mark.parametrize(
        ("metric", "limit_val", "below_val", "at_val", "above_val"),
        [
            ("cpu_pct", 90.0, 89.99, 90.0, 95.0),
            ("ram_pct", 90.0, 89.99, 90.0, 92.0),
            ("disk_pct", 90.0, 89.99, 90.0, 99.0),
            ("disk_growth_pct_per_min", 2.0, 1.99, 2.0, 5.0),
        ],
    )
    def test_level_each_metric_independently(
        self,
        metric: str,
        limit_val: float,
        below_val: float,
        at_val: float,
        above_val: float,
    ) -> None:
        limits = FixedLimits.from_thresholds(
            {
                "cpu_pct": 90.0,
                "ram_pct": 90.0,
                "disk_pct": 90.0,
                "disk_growth_pct_per_min": 2.0,
            }
        )
        base = {
            "cpu_pct": 10.0,
            "ram_pct": 10.0,
            "disk_pct": 10.0,
            "disk_growth_pct_per_min": 0.0,
        }

        # Below limit -> NORMAL
        below_sample = make_sample(**{**base, metric: below_val})
        assert limits.level(below_sample) == DetectionLevel.NORMAL

        # At limit -> UPPER
        at_sample = make_sample(**{**base, metric: at_val})
        assert limits.level(at_sample) == DetectionLevel.UPPER

        # Above limit -> UPPER
        above_sample = make_sample(**{**base, metric: above_val})
        assert limits.level(above_sample) == DetectionLevel.UPPER

    def test_negative_growth_never_breaches(self) -> None:
        limits = FixedLimits.from_thresholds(
            {
                "cpu_pct": 90.0,
                "ram_pct": 90.0,
                "disk_pct": 90.0,
                "disk_growth_pct_per_min": 2.0,
            }
        )
        sample = make_sample(
            cpu_pct=10.0,
            ram_pct=10.0,
            disk_pct=10.0,
            disk_growth_pct_per_min=-10.0,
        )
        assert limits.level(sample) == DetectionLevel.NORMAL

    @settings(derandomize=True, deadline=None)
    @given(
        cpu=st.floats(min_value=0.0, max_value=100.0),
        ram=st.floats(min_value=0.0, max_value=100.0),
        disk=st.floats(min_value=0.0, max_value=100.0),
        growth=st.floats(min_value=-50.0, max_value=50.0),
        delta=st.floats(min_value=0.0, max_value=20.0),
    )
    def test_property_monotonic_and_binary_levels(
        self,
        cpu: float,
        ram: float,
        disk: float,
        growth: float,
        delta: float,
    ) -> None:
        limits = FixedLimits.from_thresholds(
            {
                "cpu_pct": 90.0,
                "ram_pct": 90.0,
                "disk_pct": 90.0,
                "disk_growth_pct_per_min": 2.0,
            }
        )
        s1 = make_sample(
            cpu_pct=cpu,
            ram_pct=ram,
            disk_pct=disk,
            disk_growth_pct_per_min=growth,
        )
        lvl1 = limits.level(s1)
        assert lvl1 in (DetectionLevel.NORMAL, DetectionLevel.UPPER)

        # Raising any metric never lowers the level
        s2 = make_sample(
            cpu_pct=min(100.0, cpu + delta),
            ram_pct=ram,
            disk_pct=disk,
            disk_growth_pct_per_min=growth,
        )
        lvl2 = limits.level(s2)
        assert lvl2 >= lvl1

        s3 = make_sample(
            cpu_pct=cpu,
            ram_pct=min(100.0, ram + delta),
            disk_pct=disk,
            disk_growth_pct_per_min=growth,
        )
        lvl3 = limits.level(s3)
        assert lvl3 >= lvl1

        s4 = make_sample(
            cpu_pct=cpu,
            ram_pct=ram,
            disk_pct=min(100.0, disk + delta),
            disk_growth_pct_per_min=growth,
        )
        lvl4 = limits.level(s4)
        assert lvl4 >= lvl1

        s5 = make_sample(
            cpu_pct=cpu,
            ram_pct=ram,
            disk_pct=disk,
            disk_growth_pct_per_min=growth + delta,
        )
        lvl5 = limits.level(s5)
        assert lvl5 >= lvl1
