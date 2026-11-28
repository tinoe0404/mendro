"""Tests for testbed settings."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from testbed.settings import TestbedSettings, load_settings


def test_settings_defaults_match_v1_design() -> None:
    settings = TestbedSettings()
    assert settings.sandbox_root == Path("/sandbox")
    assert settings.labels_dir == Path("/var/lib/mendro-testbed/labels")
    assert settings.app_dir == Path("/sandbox/app")
    assert settings.tmp_dir == Path("/sandbox/app/tmp")
    assert settings.logs_dir == Path("/sandbox/app/logs")
    assert settings.config_dir == Path("/sandbox/app/config")
    assert settings.config_file == Path("/sandbox/app/config/settings.yaml")
    assert settings.ballast_dir == Path("/sandbox/ballast")


def test_settings_is_frozen() -> None:
    settings = TestbedSettings()
    with pytest.raises(FrozenInstanceError):
        settings.sandbox_root = Path("/other")  # type: ignore[misc]


def test_settings_environment_overrides(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_root = tmp_path / "custom_sandbox"
    custom_labels = tmp_path / "custom_labels"
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(custom_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(custom_labels))

    settings = load_settings()
    assert settings.sandbox_root == custom_root
    assert settings.labels_dir == custom_labels
    assert settings.app_dir == custom_root / "app"
    assert settings.tmp_dir == custom_root / "app" / "tmp"
    assert settings.logs_dir == custom_root / "app" / "logs"
    assert settings.config_dir == custom_root / "app" / "config"
    assert settings.config_file == custom_root / "app" / "config" / "settings.yaml"
    assert settings.ballast_dir == custom_root / "ballast"


def test_derived_paths_follow_sandbox_root() -> None:
    custom_root = Path("/opt/my_sandbox")
    settings = TestbedSettings(sandbox_root=custom_root)
    assert settings.sandbox_root == custom_root
    assert settings.app_dir == Path("/opt/my_sandbox/app")
    assert settings.tmp_dir == Path("/opt/my_sandbox/app/tmp")
    assert settings.logs_dir == Path("/opt/my_sandbox/app/logs")
    assert settings.config_dir == Path("/opt/my_sandbox/app/config")
    assert settings.config_file == Path("/opt/my_sandbox/app/config/settings.yaml")
    assert settings.ballast_dir == Path("/opt/my_sandbox/ballast")
