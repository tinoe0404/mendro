"""Baseline band definition and verification for the testbed VM."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from testbed.scripts.ports import MetricsReader, Sleeper


@dataclass(frozen=True)
class BaselineBand:
    """Expected healthy metric bands with load running.

    CPU and disk defaults were confirmed by V1-5 VM measurement; RAM lower bound
    was corrected from 5.0% to 1.0% from VM measurement (see Decision 0015).
    To be re-checked during V1-7.
    """

    cpu_min: float = 20.0  # confirmed by VM measurement (27.83%, 23.00% in V1-5)
    cpu_max: float = 32.0  # confirmed by VM measurement (Decision 0015)
    ram_min: float = 1.0  # corrected from 5.0% after VM measurement (4.00% in V1-5)
    ram_max: float = 60.0  # confirmed by VM measurement (Decision 0015)
    disk_min: float = 40.0  # confirmed by VM measurement (53.20% in V1-5)
    disk_max: float = 60.0  # confirmed by VM measurement (Decision 0015)


@dataclass(frozen=True)
class MetricCheckResult:
    """Single metric check result against a baseline band."""

    name: str
    value: float
    min_val: float
    max_val: float
    in_band: bool


@dataclass(frozen=True)
class BaselineCheckResult:
    """Structured result for all baseline metrics."""

    cpu: MetricCheckResult
    ram: MetricCheckResult
    disk: MetricCheckResult
    attempts: int

    @property
    def in_band(self) -> bool:
        """Return True only when all metrics are within their bands."""
        return self.cpu.in_band and self.ram.in_band and self.disk.in_band


def _check_metric(
    name: str, value: float, min_val: float, max_val: float
) -> MetricCheckResult:
    return MetricCheckResult(
        name=name,
        value=value,
        min_val=min_val,
        max_val=max_val,
        in_band=min_val <= value <= max_val,
    )


def verify_baseline(
    metrics: MetricsReader,
    sleeper: Sleeper,
    disk_path: Path,
    band: BaselineBand = BaselineBand(),
    samples: int = 3,
    sample_window_s: float = 2.0,
    max_retries: int = 3,
    retry_delay_s: float = 5.0,
) -> BaselineCheckResult:
    """Sample CPU, RAM, and disk over a window with bounded retries."""
    if samples < 1:
        raise ValueError(f"samples must be >= 1, got {samples}")
    if max_retries < 1:
        raise ValueError(f"max_retries must be >= 1, got {max_retries}")

    last_result: BaselineCheckResult | None = None
    for attempt in range(1, max_retries + 1):
        cpu_readings: list[float] = []
        ram_readings: list[float] = []
        disk_readings: list[float] = []

        for idx in range(samples):
            cpu_readings.append(metrics.cpu_pct(sample_window_s))
            ram_readings.append(metrics.ram_pct())
            disk_readings.append(metrics.disk_pct(disk_path))
            if idx < samples - 1:
                sleeper.sleep(sample_window_s)

        cpu_mean = sum(cpu_readings) / len(cpu_readings)
        ram_mean = sum(ram_readings) / len(ram_readings)
        disk_mean = sum(disk_readings) / len(disk_readings)

        result = BaselineCheckResult(
            cpu=_check_metric("cpu_pct", cpu_mean, band.cpu_min, band.cpu_max),
            ram=_check_metric("ram_pct", ram_mean, band.ram_min, band.ram_max),
            disk=_check_metric("disk_pct", disk_mean, band.disk_min, band.disk_max),
            attempts=attempt,
        )
        if result.in_band:
            return result

        last_result = result
        if attempt < max_retries:
            sleeper.sleep(retry_delay_s)

    assert last_result is not None
    return last_result
