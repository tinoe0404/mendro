"""Synthetic telemetry generator for normal and faulty machine profiles.

Pure logic generator producing deterministic sequences of Sample readings
under normal load and injected fault scenarios. No I/O, no system clock,
and no global random state.
"""

import math
from collections.abc import Callable

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from mendro.config.settings import CollectorSettings
from mendro.models import FaultType, Sample

# Global defaults sourced from CollectorSettings
_collector_defaults = CollectorSettings()

DEFAULT_SEED: int = 1234
DEFAULT_START_TS: float = 1_700_000_000.0

# Normal load parameters
CPU_MEAN: float = 25.0
CPU_DAILY_AMPLITUDE: float = 8.0
CPU_DAILY_PERIOD_S: float = 86400.0
CPU_AR_PHI: float = 0.9
CPU_AR_NOISE_SD: float = 3.0
CPU_BURST_PROB: float = 0.004
CPU_BURST_MIN_LEN: int = 3
CPU_BURST_MAX_LEN: int = 10
CPU_BURST_MIN_HEIGHT: float = 20.0
CPU_BURST_MAX_HEIGHT: float = 35.0

RAM_MEAN: float = 48.0
RAM_STEP_SD: float = 0.15
RAM_REVERSION_SPEED: float = 0.001

DISK_START: float = 55.0
DISK_DRIFT_PER_MIN: float = 0.0005
DISK_NOISE_SD: float = 0.02

NET_MEDIAN: float = 150.0
NET_SIGMA: float = 0.9
NET_SPIKE_PROB: float = 0.002
NET_SPIKE_MIN_MULT: float = 5.0
NET_SPIKE_MAX_MULT: float = 10.0

# Fault shape constants
DISK_TEMP_FILES_RATE: float = 0.6
DISK_LOGS_RATE: float = 0.12
MEMORY_LEAK_RATE: float = 0.25
SERVICE_DOWN_CPU_MULT: float = 0.15
SERVICE_DOWN_NET_MULT: float = 0.1
CONFIG_ERROR_CPU_ADD: float = 45.0
RAM_CAP: float = 99.0
DISK_CAP: float = 99.0


class SyntheticConfig(BaseModel):
    """Configuration controlling the synthetic generator."""

    model_config = ConfigDict(frozen=True)

    seed: int = DEFAULT_SEED
    interval_s: float = Field(default=_collector_defaults.interval_s)
    growth_window_s: float = Field(default=_collector_defaults.growth_window_s)
    start_ts: float = DEFAULT_START_TS

    @model_validator(mode="after")
    def validate_rules(self) -> "SyntheticConfig":
        if not math.isfinite(self.interval_s) or self.interval_s <= 0.0:
            raise ValueError("interval_s must be a finite positive number")
        if not math.isfinite(self.growth_window_s):
            raise ValueError("growth_window_s must be a finite number")
        if self.growth_window_s < 3.0 * self.interval_s:
            raise ValueError(
                f"growth_window_s must be at least 3 * interval_s ({3.0 * self.interval_s})"
            )
        if not math.isfinite(self.start_ts):
            raise ValueError("start_ts must be a finite number")
        return self


class FaultLabel(BaseModel):
    """Ground-truth metadata identifying an injected fault episode."""

    model_config = ConfigDict(frozen=True)

    fault_type: FaultType
    onset_ts: float
    end_ts: float

    @model_validator(mode="after")
    def validate_rules(self) -> "FaultLabel":
        if self.fault_type == FaultType.UNKNOWN:
            raise ValueError("fault_type must not be unknown")
        if not math.isfinite(self.onset_ts) or not math.isfinite(self.end_ts):
            raise ValueError("onset_ts and end_ts must be finite numbers")
        if self.end_ts <= self.onset_ts:
            raise ValueError("end_ts must be strictly greater than onset_ts")
        return self


class LabelledSeries(BaseModel):
    """A series of metric samples accompanied by an optional fault label."""

    model_config = ConfigDict(frozen=True)

    samples: list[Sample]
    label: FaultLabel | None = None


def _transform_disk_temp_files(
    cpu: np.ndarray,
    ram: np.ndarray,
    disk: np.ndarray,
    net: np.ndarray,
    onset_index: int,
    duration_samples: int,
    interval_s: float,
) -> None:
    """Fast linear disk ramp modeling accumulating temp files."""
    onset_val = disk[onset_index]
    for j in range(duration_samples):
        elapsed_min = (j + 1) * (interval_s / 60.0)
        disk[onset_index + j] = min(DISK_CAP, onset_val + DISK_TEMP_FILES_RATE * elapsed_min)


def _transform_disk_logs(
    cpu: np.ndarray,
    ram: np.ndarray,
    disk: np.ndarray,
    net: np.ndarray,
    onset_index: int,
    duration_samples: int,
    interval_s: float,
) -> None:
    """Slower linear disk ramp modeling verbose debug logging."""
    onset_val = disk[onset_index]
    for j in range(duration_samples):
        elapsed_min = (j + 1) * (interval_s / 60.0)
        disk[onset_index + j] = min(DISK_CAP, onset_val + DISK_LOGS_RATE * elapsed_min)


def _transform_memory_leak(
    cpu: np.ndarray,
    ram: np.ndarray,
    disk: np.ndarray,
    net: np.ndarray,
    onset_index: int,
    duration_samples: int,
    interval_s: float,
) -> None:
    """Linear RAM ramp modeling an unbounded in-memory cache leak."""
    onset_val = ram[onset_index]
    for j in range(duration_samples):
        elapsed_min = (j + 1) * (interval_s / 60.0)
        ram[onset_index + j] = min(RAM_CAP, onset_val + MEMORY_LEAK_RATE * elapsed_min)


def _transform_service_down(
    cpu: np.ndarray,
    ram: np.ndarray,
    disk: np.ndarray,
    net: np.ndarray,
    onset_index: int,
    duration_samples: int,
    interval_s: float,
) -> None:
    """Step reduction in CPU and network representing a crashed dependent daemon.

    Note: This is an honest PLACEHOLDER signature. Metrics-only anomaly detection
    can only observe faults that produce measurable telemetry changes. Phase V1
    must ensure the real VM service-down fault script produces an observable
    metric footprint (e.g. app failing in a spin loop or traffic halting).
    """
    for j in range(duration_samples):
        idx = onset_index + j
        cpu[idx] *= SERVICE_DOWN_CPU_MULT
        net[idx] *= SERVICE_DOWN_NET_MULT


def _transform_config_error(
    cpu: np.ndarray,
    ram: np.ndarray,
    disk: np.ndarray,
    net: np.ndarray,
    onset_index: int,
    duration_samples: int,
    interval_s: float,
) -> None:
    """Step increase in CPU representing a misconfigured tight polling loop.

    Note: This is an honest PLACEHOLDER signature. Metrics-only anomaly detection
    can only observe faults that produce measurable telemetry changes. Phase V1
    must ensure the real VM config-error fault script produces an observable
    metric footprint (e.g. high-frequency reconnects or logging storms).
    """
    for j in range(duration_samples):
        idx = onset_index + j
        cpu[idx] = min(100.0, cpu[idx] + CONFIG_ERROR_CPU_ADD)


TRANSFORMS: dict[
    FaultType,
    Callable[[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int, int, float], None],
] = {
    FaultType.DISK_TEMP_FILES: _transform_disk_temp_files,
    FaultType.DISK_LOGS: _transform_disk_logs,
    FaultType.MEMORY_LEAK: _transform_memory_leak,
    FaultType.SERVICE_DOWN: _transform_service_down,
    FaultType.CONFIG_ERROR: _transform_config_error,
}


def _generate_raw_arrays(
    n_samples: int, config: SyntheticConfig
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Generate the normal raw metric arrays using independent child random streams."""
    ss = np.random.SeedSequence(config.seed)
    children = ss.spawn(7)
    rng_cpu_noise = np.random.default_rng(children[0])
    rng_cpu_burst = np.random.default_rng(children[1])
    rng_ram = np.random.default_rng(children[2])
    rng_disk = np.random.default_rng(children[3])
    rng_net = np.random.default_rng(children[4])
    rng_net_spikes = np.random.default_rng(children[5])
    # children[6] is reserved for fault noise

    t = np.arange(n_samples) * config.interval_s

    # CPU: base + daily cycle + AR(1) stationary noise + short bursts
    cpu_daily = CPU_DAILY_AMPLITUDE * np.sin(2.0 * np.pi * t / CPU_DAILY_PERIOD_S)
    innov_sd = CPU_AR_NOISE_SD * math.sqrt(1.0 - CPU_AR_PHI**2)
    cpu_innov = rng_cpu_noise.normal(0.0, innov_sd, size=n_samples)
    cpu_ar = np.zeros(n_samples, dtype=np.float64)
    cpu_ar[0] = cpu_innov[0]
    for i in range(1, n_samples):
        cpu_ar[i] = CPU_AR_PHI * cpu_ar[i - 1] + cpu_innov[i]

    cpu_bursts = np.zeros(n_samples, dtype=np.float64)
    i = 0
    while i < n_samples:
        if rng_cpu_burst.uniform() < CPU_BURST_PROB:
            dur = int(rng_cpu_burst.integers(CPU_BURST_MIN_LEN, CPU_BURST_MAX_LEN + 1))
            h = float(rng_cpu_burst.uniform(CPU_BURST_MIN_HEIGHT, CPU_BURST_MAX_HEIGHT))
            end = min(n_samples, i + dur)
            cpu_bursts[i:end] += h
            i = end
        else:
            i += 1

    cpu = CPU_MEAN + cpu_daily + cpu_ar + cpu_bursts

    # RAM: mean-reverting walk
    ram_innov = rng_ram.normal(0.0, RAM_STEP_SD, size=n_samples)
    ram = np.zeros(n_samples, dtype=np.float64)
    ram[0] = RAM_MEAN + ram_innov[0]
    for i in range(1, n_samples):
        ram[i] = ram[i - 1] + RAM_REVERSION_SPEED * (RAM_MEAN - ram[i - 1]) + ram_innov[i]

    # Disk: starting level + linear drift + normal noise
    dt_min = t / 60.0
    disk_noise = rng_disk.normal(0.0, DISK_NOISE_SD, size=n_samples)
    disk = DISK_START + DISK_DRIFT_PER_MIN * dt_min + disk_noise

    # Net: log-normal + rare multi-fold spikes
    net = rng_net.lognormal(math.log(NET_MEDIAN), NET_SIGMA, size=n_samples)
    for j in range(n_samples):
        if rng_net_spikes.uniform() < NET_SPIKE_PROB:
            mult = rng_net_spikes.uniform(NET_SPIKE_MIN_MULT, NET_SPIKE_MAX_MULT)
            net[j] *= mult

    timestamps = config.start_ts + t
    return timestamps, cpu, ram, disk, net


def _compute_growth(disk: np.ndarray, config: SyntheticConfig) -> np.ndarray:
    """Compute trailing rate of disk growth over growth_window_s.

    Note: The synthetic generator computes growth rate as a trailing difference
    (disk[t] - disk[t - k]) / elapsed_minutes over the window. The real collector
    uses a least-squares linear regression slope. This deliberate simplification
    is intentional for synthetic data generation; Phase V2 validates against
    real collector slope estimates.
    """
    n_samples = len(disk)
    k = int(round(config.growth_window_s / config.interval_s))
    growth = np.zeros(n_samples, dtype=np.float64)
    if n_samples > k and k > 0:
        elapsed_min = (k * config.interval_s) / 60.0
        growth[k:] = (disk[k:] - disk[:-k]) / elapsed_min
    return growth


def generate_normal(n_samples: int, config: SyntheticConfig | None = None) -> list[Sample]:
    """Generate a series of synthetic metric samples under normal operation.

    Args:
        n_samples: Number of samples to generate (must be >= 1).
        config: Optional synthetic generator configuration.

    Returns:
        list[Sample]: Generated metric samples.

    Raises:
        ValueError: If n_samples is less than 1.
    """
    if n_samples < 1:
        raise ValueError("n_samples must be at least 1")

    cfg = config if config is not None else SyntheticConfig()
    timestamps, cpu, ram, disk, net = _generate_raw_arrays(n_samples, cfg)

    growth = _compute_growth(disk, cfg)

    cpu = np.clip(cpu, 0.0, 100.0)
    ram = np.clip(ram, 0.0, 100.0)
    disk = np.clip(disk, 0.0, 100.0)
    net = np.clip(net, 0.0, None)

    return [
        Sample(
            timestamp=float(ts),
            cpu_pct=float(c),
            ram_pct=float(r),
            disk_pct=float(d),
            disk_growth_pct_per_min=float(g),
            net_kbps=float(nt),
            during_incident=False,
            llm_running=False,
        )
        for ts, c, r, d, g, nt in zip(timestamps, cpu, ram, disk, growth, net, strict=True)
    ]


def generate_faulty(
    fault_type: FaultType,
    n_samples: int,
    onset_index: int,
    duration_samples: int,
    config: SyntheticConfig | None = None,
) -> LabelledSeries:
    """Generate synthetic metric samples with an injected fault shape.

    Args:
        fault_type: Target fault type to inject (must be one of 5 real faults).
        n_samples: Total number of samples in the output series (must be >= 1).
        onset_index: Sample index where fault begins (must be >= 0).
        duration_samples: Length of the fault episode in samples (must be >= 1).
        config: Optional generator configuration.

    Returns:
        LabelledSeries: Generated samples containing the injected fault and label.

    Raises:
        ValueError: If fault_type is unknown, parameters are invalid, or
            onset_index + duration_samples exceeds n_samples.
    """
    if fault_type == FaultType.UNKNOWN or fault_type not in TRANSFORMS:
        raise ValueError("fault_type must be one of the five real faults (not unknown)")
    if n_samples < 1:
        raise ValueError("n_samples must be at least 1")
    if onset_index < 0:
        raise ValueError("onset_index must be non-negative")
    if duration_samples < 1:
        raise ValueError("duration_samples must be at least 1")
    if onset_index + duration_samples > n_samples:
        raise ValueError("onset_index + duration_samples must not exceed n_samples")

    cfg = config if config is not None else SyntheticConfig()
    timestamps, cpu, ram, disk, net = _generate_raw_arrays(n_samples, cfg)

    # Apply specific fault transform directly to metric arrays
    TRANSFORMS[fault_type](cpu, ram, disk, net, onset_index, duration_samples, cfg.interval_s)

    # Recompute growth from disk (captures disk ramp modifications)
    growth = _compute_growth(disk, cfg)

    cpu = np.clip(cpu, 0.0, 100.0)
    ram = np.clip(ram, 0.0, 100.0)
    disk = np.clip(disk, 0.0, 100.0)
    net = np.clip(net, 0.0, None)

    onset_ts = float(timestamps[onset_index])
    end_ts = onset_ts + duration_samples * cfg.interval_s
    label = FaultLabel(fault_type=fault_type, onset_ts=onset_ts, end_ts=end_ts)

    samples = [
        Sample(
            timestamp=float(ts),
            cpu_pct=float(c),
            ram_pct=float(r),
            disk_pct=float(d),
            disk_growth_pct_per_min=float(g),
            net_kbps=float(nt),
            during_incident=False,
            llm_running=False,
        )
        for ts, c, r, d, g, nt in zip(timestamps, cpu, ram, disk, growth, net, strict=True)
    ]

    return LabelledSeries(samples=samples, label=label)
