"""Pytest configuration and shared fixtures for testbed tests."""

from __future__ import annotations

from pathlib import Path

import pytest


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
