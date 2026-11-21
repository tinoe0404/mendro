"""Tests for feature extraction in backend/src/mendro/detector/features.py."""

import numpy as np
import pytest

from mendro.collector.fakes import make_sample
from mendro.detector.features import FEATURE_NAMES, to_features, to_matrix
from mendro.models import Sample


class TestFeatures:
    def test_feature_names_order(self) -> None:
        expected = (
            "cpu_pct",
            "ram_pct",
            "disk_pct",
            "disk_growth_pct_per_min",
            "net_kbps",
        )
        assert expected == FEATURE_NAMES

    def test_feature_names_match_sample_fields(self) -> None:
        sample_fields = set(Sample.model_fields.keys())
        for name in FEATURE_NAMES:
            assert name in sample_fields, f"{name} is not a valid Sample field"

    def test_to_features_exact_order(self) -> None:
        sample = make_sample(
            cpu_pct=12.5,
            ram_pct=34.0,
            disk_pct=56.2,
            disk_growth_pct_per_min=-0.5,
            net_kbps=1024.0,
        )
        feats = to_features(sample)
        assert feats == (12.5, 34.0, 56.2, -0.5, 1024.0)

    @pytest.mark.parametrize(
        "metric_name",
        ["cpu_pct", "ram_pct", "disk_pct", "disk_growth_pct_per_min", "net_kbps"],
    )
    @pytest.mark.parametrize("bad_val", [float("nan"), float("inf"), float("-inf")])
    def test_to_features_rejects_non_finite_values(self, metric_name: str, bad_val: float) -> None:
        sample = make_sample(**{metric_name: bad_val})
        with pytest.raises(ValueError, match=f"Non-finite value for feature '{metric_name}'"):
            to_features(sample)

    def test_to_matrix_shape_and_dtype(self) -> None:
        s1 = make_sample(
            cpu_pct=10.0,
            ram_pct=20.0,
            disk_pct=30.0,
            disk_growth_pct_per_min=1.0,
            net_kbps=100.0,
        )
        s2 = make_sample(
            cpu_pct=40.0,
            ram_pct=50.0,
            disk_pct=60.0,
            disk_growth_pct_per_min=2.0,
            net_kbps=200.0,
        )
        mat = to_matrix([s1, s2])
        assert isinstance(mat, np.ndarray)
        assert mat.shape == (2, 5)
        assert mat.dtype == np.float64
        assert np.array_equal(
            mat,
            np.array(
                [
                    [10.0, 20.0, 30.0, 1.0, 100.0],
                    [40.0, 50.0, 60.0, 2.0, 200.0],
                ],
                dtype=np.float64,
            ),
        )

    def test_to_matrix_empty_input(self) -> None:
        mat = to_matrix([])
        assert isinstance(mat, np.ndarray)
        assert mat.shape == (0, 5)
        assert mat.dtype == np.float64
