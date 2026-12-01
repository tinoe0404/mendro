"""Minimum signature thresholds for the five testbed faults."""

from __future__ import annotations

from dataclasses import dataclass

from testbed.faults.labels import FaultType


@dataclass(frozen=True)
class SignatureMinimum:
    """Minimum observable effect required for a fault to pass signature check.

    All thresholds and run durations are proposals to be confirmed in the VM.
    """

    fault_type: FaultType
    metric: str
    direction: str
    threshold: float
    min_duration_s: float
    max_run_s: int
    pre_onset_s: int
    proposal: bool = True  # proposal, confirm in VM
    secondary_threshold: float | None = None


SIGNATURE_MINIMUMS: tuple[SignatureMinimum, ...] = (
    SignatureMinimum(
        fault_type=FaultType.DISK_TEMP_FILES,
        metric="disk_growth_per_min",
        direction="up",
        threshold=0.5,  # proposal, confirm in VM (points/min sustained 5 min, OR disk >= 90%)
        min_duration_s=300.0,
        max_run_s=900,
        pre_onset_s=600,
        secondary_threshold=90.0,
    ),
    SignatureMinimum(
        fault_type=FaultType.DISK_LOGS,
        metric="disk_growth_per_min",
        direction="up",
        threshold=0.2,  # proposal, confirm in VM (points/min sustained 5 min)
        min_duration_s=300.0,
        max_run_s=600,
        pre_onset_s=120,
    ),
    SignatureMinimum(
        fault_type=FaultType.MEMORY_LEAK,
        metric="ram_delta_pct",
        direction="up",
        threshold=10.0,  # proposal, confirm in VM (revised from 15 for 1.5 GB ceiling)
        min_duration_s=0.0,
        max_run_s=1200,
        pre_onset_s=120,
    ),
    SignatureMinimum(
        fault_type=FaultType.SERVICE_DOWN,
        metric="cpu_delta_abs_pct",
        direction="either",
        threshold=10.0,  # proposal, confirm in VM (|delta| >= 10 for >= 60 s)
        min_duration_s=60.0,
        max_run_s=180,
        pre_onset_s=120,
    ),
    SignatureMinimum(
        fault_type=FaultType.CONFIG_ERROR,
        metric="config_error_combo",
        direction="up_or_down_ratio",
        threshold=10.0,  # proposal, confirm in VM (CPU up >= 10 OR cs down >= 5x)
        min_duration_s=0.0,
        max_run_s=180,
        pre_onset_s=120,
        secondary_threshold=5.0,
    ),
)

MINIMUMS_BY_FAULT: dict[FaultType, SignatureMinimum] = {
    item.fault_type: item for item in SIGNATURE_MINIMUMS
}
