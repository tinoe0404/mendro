"""Tests for the config store with last-good reload."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from testbed.shopapp.config import AppConfig, ConfigStore
from testbed.tests.conftest import FakeClock


class TestAppConfigDefaults:
    def test_defaults(self) -> None:
        cfg = AppConfig()
        assert cfg.reload_interval_s == 5.0
        assert cfg.log_level == "INFO"
        assert cfg.background_workers == 1
        assert cfg.report_interval_s == 60.0

    def test_is_frozen(self) -> None:
        cfg = AppConfig()
        with pytest.raises(ValidationError):
            cfg.reload_interval_s = 10.0  # type: ignore[misc]


class TestConfigStoreLoad:
    def test_load_valid_file(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(
            yaml.dump({"reload_interval_s": 10.0, "log_level": "DEBUG"})
        )
        store = ConfigStore(cfg_file, clock=FakeClock())
        store.load()
        assert store.config.reload_interval_s == 10.0
        assert store.config.log_level == "DEBUG"
        assert store.last_error is None

    def test_load_missing_file_keeps_defaults(self, config_dir: Path) -> None:
        cfg_file = config_dir / "nonexistent.yaml"
        store = ConfigStore(cfg_file, clock=FakeClock())
        store.load()
        assert store.config == AppConfig()
        assert store.last_error is not None

    def test_load_malformed_yaml_keeps_last_good(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(yaml.dump({"reload_interval_s": 2.0}))
        clock = FakeClock()
        store = ConfigStore(cfg_file, clock=clock)
        store.load()
        assert store.config.reload_interval_s == 2.0
        assert store.last_error is None

        cfg_file.write_text("{{{{invalid yaml: [")
        clock.advance(100.0)
        store.reload_if_changed()
        assert store.config.reload_interval_s == 2.0
        assert store.last_error is not None

    def test_faulty_but_well_typed_values_load(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(
            yaml.dump(
                {
                    "reload_interval_s": 0,
                    "background_workers": 8,
                    "report_interval_s": 0,
                }
            )
        )
        store = ConfigStore(cfg_file, clock=FakeClock())
        store.load()
        assert store.config.reload_interval_s == 0.0
        assert store.config.background_workers == 8
        assert store.config.report_interval_s == 0.0
        assert store.last_error is None


class TestConfigStoreReload:
    def test_reload_picks_up_changes(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(yaml.dump({"log_level": "INFO"}))
        clock = FakeClock(start=1000.0)
        store = ConfigStore(cfg_file, clock=clock)
        store.load()
        assert store.config.log_level == "INFO"

        cfg_file.write_text(yaml.dump({"log_level": "DEBUG"}))
        clock.advance(100.0)
        store.reload_if_changed()
        assert store.config.log_level == "DEBUG"

    def test_reload_rate_limited(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(yaml.dump({"reload_interval_s": 10.0, "log_level": "INFO"}))
        clock = FakeClock(start=1000.0)
        store = ConfigStore(cfg_file, clock=clock)
        store.load()

        cfg_file.write_text(
            yaml.dump({"reload_interval_s": 10.0, "log_level": "DEBUG"})
        )
        clock.advance(1.0)
        store.reload_if_changed()
        assert store.config.log_level == "INFO"

        clock.advance(10.0)
        store.reload_if_changed()
        assert store.config.log_level == "DEBUG"

    def test_missing_file_during_reload_keeps_last_good(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(yaml.dump({"log_level": "WARN"}))
        clock = FakeClock(start=1000.0)
        store = ConfigStore(cfg_file, clock=clock)
        store.load()
        assert store.config.log_level == "WARN"
        assert store.last_error is None

        cfg_file.unlink()
        clock.advance(100.0)
        store.reload_if_changed()
        assert store.config.log_level == "WARN"
        assert store.last_error is not None


class TestConfigStoreYamlSafety:
    def test_yaml_safe_load_rejects_python_object(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text("log_level: !!python/object/apply:os.system ['echo pwned']")
        store = ConfigStore(cfg_file, clock=FakeClock())
        store.load()
        assert store.config == AppConfig()
        assert store.last_error is not None


class TestConfigStoreVersionAndMtime:
    def test_version_increments_on_reload(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(yaml.dump({"log_level": "INFO"}))
        clock = FakeClock(start=1000.0)
        store = ConfigStore(cfg_file, clock=clock)
        store.load()
        v1 = store.version

        cfg_file.write_text(yaml.dump({"log_level": "DEBUG"}))
        clock.advance(100.0)
        store.reload_if_changed()
        assert store.version > v1

    def test_mtime_tracks_file(self, config_dir: Path) -> None:
        cfg_file = config_dir / "settings.yaml"
        cfg_file.write_text(yaml.dump({"log_level": "INFO"}))
        store = ConfigStore(cfg_file, clock=FakeClock())
        store.load()
        assert store.config_mtime is not None
