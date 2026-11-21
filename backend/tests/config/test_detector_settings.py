"""Tests for DetectorSettings in backend/src/mendro/config/settings.py."""

import pytest
from pydantic import ValidationError

from mendro.config.settings import DetectorSettings


class TestDetectorSettings:
    def test_defaults_match_design(self) -> None:
        cfg = DetectorSettings()
        assert cfg.n_estimators == 200
        assert cfg.seed == 42
        assert cfg.lower_percentile == 99.0
        assert cfg.upper_percentile == 99.9
        assert cfg.persistence_m == 3
        assert cfg.persistence_n == 5
        assert cfg.clear_samples == 5
        assert cfg.max_gap_s == 30.0
        assert cfg.min_train_samples == 1000
        assert cfg.train_window_s == 86400.0
        assert cfg.exclusion_margin_s == 300.0
        assert cfg.retrain_check_interval_s == 300.0
        assert cfg.retrain_interval_s == 3600.0

    def test_is_frozen(self) -> None:
        cfg = DetectorSettings()
        with pytest.raises(ValidationError):
            cfg.seed = 99  # type: ignore[misc]

    @pytest.mark.parametrize("bad_estimators", [0, -1, -50])
    def test_rejects_n_estimators_less_than_one(self, bad_estimators: int) -> None:
        with pytest.raises(ValidationError, match="n_estimators must be at least 1"):
            DetectorSettings(n_estimators=bad_estimators)

    @pytest.mark.parametrize("bad_lower", [0.0, -1.0, -50.0])
    def test_rejects_non_positive_lower_percentile(self, bad_lower: float) -> None:
        with pytest.raises(ValidationError, match="lower_percentile must be greater than 0"):
            DetectorSettings(lower_percentile=bad_lower)

    @pytest.mark.parametrize(
        ("lower", "upper"),
        [
            (99.0, 99.0),
            (99.5, 99.0),
            (99.9, 90.0),
        ],
    )
    def test_rejects_lower_not_strictly_less_than_upper(
        self, lower: float, upper: float
    ) -> None:
        with pytest.raises(
            ValidationError,
            match="lower_percentile must be strictly less than upper_percentile",
        ):
            DetectorSettings(lower_percentile=lower, upper_percentile=upper)

    @pytest.mark.parametrize("bad_upper", [100.0, 100.5, 150.0])
    def test_rejects_upper_percentile_not_less_than_100(self, bad_upper: float) -> None:
        with pytest.raises(ValidationError, match="upper_percentile must be less than 100"):
            DetectorSettings(upper_percentile=bad_upper)

    @pytest.mark.parametrize("bad_m", [0, -1, -5])
    def test_rejects_persistence_m_less_than_one(self, bad_m: int) -> None:
        with pytest.raises(ValidationError, match="persistence_m must be at least 1"):
            DetectorSettings(persistence_m=bad_m)

    @pytest.mark.parametrize(
        ("m", "n"),
        [
            (4, 3),
            (6, 5),
            (10, 2),
        ],
    )
    def test_rejects_persistence_m_greater_than_n(self, m: int, n: int) -> None:
        with pytest.raises(
            ValidationError,
            match="persistence_m must be less than or equal to persistence_n",
        ):
            DetectorSettings(persistence_m=m, persistence_n=n)

    @pytest.mark.parametrize("bad_clear", [0, -1, -10])
    def test_rejects_clear_samples_less_than_one(self, bad_clear: int) -> None:
        with pytest.raises(ValidationError, match="clear_samples must be at least 1"):
            DetectorSettings(clear_samples=bad_clear)

    @pytest.mark.parametrize("bad_gap", [0.0, -1.0, -30.0])
    def test_rejects_non_positive_max_gap(self, bad_gap: float) -> None:
        with pytest.raises(ValidationError, match="max_gap_s must be greater than 0"):
            DetectorSettings(max_gap_s=bad_gap)

    @pytest.mark.parametrize("bad_min_train", [99, 50, 0, -1])
    def test_rejects_min_train_samples_less_than_100(self, bad_min_train: int) -> None:
        with pytest.raises(ValidationError, match="min_train_samples must be at least 100"):
            DetectorSettings(min_train_samples=bad_min_train)

    @pytest.mark.parametrize("bad_window", [0.0, -1.0, -86400.0])
    def test_rejects_non_positive_train_window(self, bad_window: float) -> None:
        with pytest.raises(ValidationError, match="train_window_s must be greater than 0"):
            DetectorSettings(train_window_s=bad_window)

    @pytest.mark.parametrize("bad_margin", [-0.001, -1.0, -300.0])
    def test_rejects_negative_exclusion_margin(self, bad_margin: float) -> None:
        with pytest.raises(ValidationError, match="exclusion_margin_s must be non-negative"):
            DetectorSettings(exclusion_margin_s=bad_margin)

    @pytest.mark.parametrize("bad_check", [0.0, -1.0, -300.0])
    def test_rejects_non_positive_retrain_check_interval(self, bad_check: float) -> None:
        with pytest.raises(
            ValidationError, match="retrain_check_interval_s must be greater than 0"
        ):
            DetectorSettings(retrain_check_interval_s=bad_check)

    @pytest.mark.parametrize(
        ("check_interval", "retrain_interval"),
        [
            (3601.0, 3600.0),
            (7200.0, 3600.0),
        ],
    )
    def test_rejects_retrain_check_greater_than_retrain_interval(
        self, check_interval: float, retrain_interval: float
    ) -> None:
        with pytest.raises(
            ValidationError,
            match="retrain_check_interval_s must be less than or equal to retrain_interval_s",
        ):
            DetectorSettings(
                retrain_check_interval_s=check_interval,
                retrain_interval_s=retrain_interval,
            )

    def test_config_warnings_clean_defaults(self) -> None:
        cfg = DetectorSettings()
        assert cfg.config_warnings(sample_interval_s=5.0) == []

    def test_config_warnings_gap_too_short(self) -> None:
        cfg = DetectorSettings(max_gap_s=5.0)
        warnings = cfg.config_warnings(sample_interval_s=5.0)
        assert len(warnings) == 1
        assert "max_gap_s" in warnings[0]
        assert "shorter than or equal to sample_interval_s" in warnings[0]

    def test_config_warnings_train_window_too_short(self) -> None:
        cfg = DetectorSettings(train_window_s=4000.0, min_train_samples=1000)
        warnings = cfg.config_warnings(sample_interval_s=5.0)
        assert len(warnings) == 1
        assert "train_window_s" in warnings[0]
        assert "too short to hold min_train_samples" in warnings[0]

    def test_config_warnings_both_triggered(self) -> None:
        cfg = DetectorSettings(max_gap_s=4.0, train_window_s=1000.0, min_train_samples=500)
        warnings = cfg.config_warnings(sample_interval_s=5.0)
        assert len(warnings) == 2
