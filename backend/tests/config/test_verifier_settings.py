"""Tests for VerifierSettings defaults and validation (Phase T6, Task B)."""

import pytest
from pydantic import ValidationError

from mendro.config.settings import Settings, VerifierSettings


def test_verifier_settings_defaults() -> None:
    settings = VerifierSettings()
    assert settings.verify_timeout_s == 5.0
    assert settings.approval_ttl_s == 30.0
    assert settings.sample_window_n == 1
    assert settings.min_usable_samples == 1
    assert settings.memory_leak_process_ram_pct == 12.5
    assert not hasattr(settings, "config_error_cpu_pct")
    assert settings.space_margin_bytes == 64 * 1024 * 1024
    assert settings.busy_connection_threshold == 12


def test_verifier_settings_is_attached_to_settings() -> None:
    assert isinstance(Settings().verifier, VerifierSettings)


def test_verifier_settings_is_frozen() -> None:
    settings = VerifierSettings()
    with pytest.raises(ValidationError):
        settings.verify_timeout_s = 1.0  # type: ignore[misc]


@pytest.mark.parametrize(
    "overrides",
    [
        {"verify_timeout_s": 0.0},
        {"approval_ttl_s": 0.0},
        {"sample_window_n": 0},
        {"min_usable_samples": 0},
        {"min_usable_samples": 2, "sample_window_n": 1},
        {"memory_leak_process_ram_pct": 0.0},
        {"memory_leak_process_ram_pct": 100.1},
        {"space_margin_bytes": -1},
        {"busy_connection_threshold": 0},
    ],
)
def test_verifier_settings_rejects_invalid_values(overrides: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        VerifierSettings(**overrides)


def test_verifier_settings_timeout_fits_inside_approval_ttl() -> None:
    settings = VerifierSettings()
    assert settings.verify_timeout_s < settings.approval_ttl_s


def test_verifier_settings_timeout_matches_collector_interval() -> None:
    settings = Settings()
    assert settings.verifier.verify_timeout_s == settings.collector.interval_s
