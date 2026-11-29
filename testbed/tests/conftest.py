"""Pytest configuration and shared fixtures for testbed tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from testbed.load.profile import LoadProfile


class FakeClock:
    """A controllable clock for deterministic testing."""

    def __init__(self, start: float = 0.0) -> None:
        self._now = start

    def time(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds

    def set(self, t: float) -> None:
        self._now = t


class FakeSleeper:
    """A sleeper test double that records sleeps without blocking."""

    def __init__(self) -> None:
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(start=1000.0)


@pytest.fixture
def fake_sleeper() -> FakeSleeper:
    return FakeSleeper()


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    d = tmp_path / "config"
    d.mkdir()
    return d


def build_load_profile(**overrides: Any) -> LoadProfile:
    """Shared test builder for LoadProfile with deterministic defaults."""
    defaults: dict[str, Any] = {
        "seed": 42,
        "base_rps": 10.0,
        "cycle_period_s": 100.0,
        "cycle_amplitude": 0.5,
        "burst_probability_per_min": 0.0,
        "burst_multiplier": 3.0,
        "burst_duration_s": 5.0,
        "max_requests_per_step": 1000,
    }
    defaults.update(overrides)
    return LoadProfile(**defaults)
