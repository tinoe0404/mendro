"""Tests for CollectorSettings in backend/src/mendro/config/settings.py."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from mendro.config.settings import CollectorSettings


class TestCollectorSettings:
    def test_defaults_match_design(self) -> None:
        cfg = CollectorSettings()
        assert cfg.interval_s == 5.0
        assert cfg.growth_window_s == 60.0
        assert cfg.disk_path == "/"
        assert cfg.db_path == ".local/mendro.db"
        assert cfg.retention_days == 14
        assert cfg.prune_interval_s == 3600.0
        assert cfg.retention_s == 14 * 86400.0
        assert cfg.own_process_names == ()
        assert cfg.otel_enabled is True

    def test_is_frozen(self) -> None:
        cfg = CollectorSettings()
        with pytest.raises(ValidationError):
            cfg.interval_s = 10.0  # type: ignore[misc]

    @pytest.mark.parametrize("bad_interval", [0.0, -1.0, -0.001])
    def test_rejects_non_positive_interval(self, bad_interval: float) -> None:
        with pytest.raises(ValidationError, match="interval_s must be greater than 0"):
            CollectorSettings(interval_s=bad_interval)

    @pytest.mark.parametrize(
        ("interval_s", "growth_window_s"),
        [
            (5.0, 14.9),
            (10.0, 29.99),
            (2.0, 5.0),
        ],
    )
    def test_rejects_growth_window_less_than_three_intervals(
        self, interval_s: float, growth_window_s: float
    ) -> None:
        with pytest.raises(
            ValidationError,
            match="growth_window_s must be at least 3 \\* interval_s",
        ):
            CollectorSettings(interval_s=interval_s, growth_window_s=growth_window_s)

    @pytest.mark.parametrize("bad_retention", [0, -1, -30])
    def test_rejects_retention_days_less_than_one(self, bad_retention: int) -> None:
        with pytest.raises(ValidationError, match="retention_days must be at least 1"):
            CollectorSettings(retention_days=bad_retention)

    @pytest.mark.parametrize("bad_prune_interval", [0.0, -1.0, -60.0])
    def test_rejects_non_positive_prune_interval(self, bad_prune_interval: float) -> None:
        with pytest.raises(ValidationError, match="prune_interval_s must be greater than 0"):
            CollectorSettings(prune_interval_s=bad_prune_interval)

    def test_retention_s_calculation(self) -> None:
        cfg = CollectorSettings(retention_days=7)
        assert cfg.retention_s == 7 * 86400.0

    def test_config_warnings_fires_when_db_under_disk_path(self, tmp_path: Path) -> None:
        disk_dir = tmp_path / "sandbox"
        disk_dir.mkdir()
        db_file = disk_dir / "app" / "mendro.db"
        cfg = CollectorSettings(disk_path=str(disk_dir), db_path=str(db_file))
        warnings = cfg.config_warnings()
        assert len(warnings) == 1
        assert "db_path is located under disk_path" in warnings[0]

    def test_config_warnings_empty_when_db_outside_disk_path(self, tmp_path: Path) -> None:
        disk_dir = tmp_path / "sandbox"
        disk_dir.mkdir()
        db_dir = tmp_path / "var" / "mendro.db"
        cfg = CollectorSettings(disk_path=str(disk_dir), db_path=str(db_dir))
        assert cfg.config_warnings() == []
