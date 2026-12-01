"""Tests for baseline band verification."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from testbed.scripts.baseline import BaselineBand, verify_baseline


class FakeSleeper:
    """Fake sleeper recording sleep durations."""

    def __init__(self) -> None:
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


class FakeMetricsReader:
    """Fake metrics reader returning queued readings."""

    def __init__(
        self,
        readings: list[tuple[float, float, float]],
    ) -> None:
        self._readings = list(readings)
        self._idx = 0

    def _current(self) -> tuple[float, float, float]:
        if self._idx < len(self._readings):
            val = self._readings[self._idx]
            self._idx += 1
            return val
        return self._readings[-1]

    def cpu_pct(self, window_s: float) -> float:
        _ = window_s
        return self._current()[0]

    def ram_pct(self) -> float:
        return self._readings[max(0, self._idx - 1)][1]

    def disk_pct(self, path: Path) -> float:
        _ = path
        return self._readings[max(0, self._idx - 1)][2]


def test_baseline_band_is_frozen() -> None:
    """BaselineBand is immutable."""
    band = BaselineBand()
    with pytest.raises(FrozenInstanceError):
        band.cpu_min = 0.0  # type: ignore[misc]


def test_verify_baseline_in_band(tmp_path: Path) -> None:
    """Returns in_band=True on first attempt when all metrics are within band."""
    metrics = FakeMetricsReader([(25.0, 20.0, 50.0)])
    sleeper = FakeSleeper()

    result = verify_baseline(
        metrics=metrics,
        sleeper=sleeper,
        disk_path=tmp_path,
        band=BaselineBand(),
        samples=3,
        sample_window_s=1.0,
        max_retries=3,
        retry_delay_s=2.0,
    )

    assert result.in_band is True
    assert result.attempts == 1
    assert result.cpu.in_band is True
    assert result.ram.in_band is True
    assert result.disk.in_band is True
    assert result.cpu.value == pytest.approx(25.0)
    assert result.ram.value == pytest.approx(20.0)
    assert result.disk.value == pytest.approx(50.0)
    assert sleeper.sleeps == [1.0, 1.0]


def test_verify_baseline_ram_4pct_is_in_band(tmp_path: Path) -> None:
    """A 4.0% RAM reading (measured in VM) is within the updated 1..60 band."""
    metrics = FakeMetricsReader([(25.0, 4.0, 50.0)])
    sleeper = FakeSleeper()

    result = verify_baseline(
        metrics=metrics,
        sleeper=sleeper,
        disk_path=tmp_path,
        band=BaselineBand(),
        samples=2,
        sample_window_s=1.0,
    )

    assert result.in_band is True
    assert result.ram.in_band is True
    assert result.ram.value == pytest.approx(4.0)


@pytest.mark.parametrize(
    ("reading", "bad_metric"),
    [
        ((5.0, 20.0, 50.0), "cpu"),
        ((80.0, 20.0, 50.0), "cpu"),
        ((25.0, 0.5, 50.0), "ram"),
        ((25.0, 95.0, 50.0), "ram"),
        ((25.0, 20.0, 10.0), "disk"),
        ((25.0, 20.0, 90.0), "disk"),
    ],
)
def test_verify_baseline_out_of_band_per_metric(
    tmp_path: Path, reading: tuple[float, float, float], bad_metric: str
) -> None:
    """Detects out-of-band per metric and fails after max_retries."""
    metrics = FakeMetricsReader([reading])
    sleeper = FakeSleeper()

    result = verify_baseline(
        metrics=metrics,
        sleeper=sleeper,
        disk_path=tmp_path,
        band=BaselineBand(),
        samples=2,
        sample_window_s=0.5,
        max_retries=2,
        retry_delay_s=3.0,
    )

    assert result.in_band is False
    assert result.attempts == 2
    assert getattr(result, bad_metric).in_band is False
    # 2 attempts * (1 sample sleep of 0.5) + 1 retry delay of 3.0
    assert sleeper.sleeps == [0.5, 3.0, 0.5]


def test_verify_baseline_recovers_on_retry(tmp_path: Path) -> None:
    """Succeeds when an initially out-of-band metric returns to band on retry."""
    metrics = FakeMetricsReader(
        [
            (45.0, 20.0, 50.0),  # attempt 1 sample 1 (high cpu)
            (45.0, 20.0, 50.0),  # attempt 1 sample 2
            (26.0, 20.0, 50.0),  # attempt 2 sample 1 (in band)
            (26.0, 20.0, 50.0),  # attempt 2 sample 2
        ]
    )
    sleeper = FakeSleeper()

    result = verify_baseline(
        metrics=metrics,
        sleeper=sleeper,
        disk_path=tmp_path,
        band=BaselineBand(),
        samples=2,
        sample_window_s=1.0,
        max_retries=3,
        retry_delay_s=5.0,
    )

    assert result.in_band is True
    assert result.attempts == 2
    assert sleeper.sleeps == [1.0, 5.0, 1.0]
