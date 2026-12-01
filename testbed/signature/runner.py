"""Signature check orchestration runner."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from testbed.faults.runner import BaselineNotCleanError
from testbed.signature.measure import SignatureResult, evaluate_fault
from testbed.signature.minimums import SignatureMinimum
from testbed.signature.ports import (
    FaultController,
    MetricsSource,
    ResetRunner,
    SignatureSample,
)

SAFETY_DISK_PCT = 85.0
SAFETY_RAM_PCT = 60.0


def run_signature_check(
    *,
    minimums: Sequence[SignatureMinimum],
    metrics: MetricsSource,
    controller: FaultController,
    reset_runner: ResetRunner,
    disk_path: Path,
    sample_interval_s: float = 10.0,
    tail_s: float = 30.0,
) -> list[SignatureResult]:
    """Run each fault in order, resetting before and after, enforcing safety limits."""
    results: list[SignatureResult] = []

    for minimum in minimums:
        baseline = reset_runner.reset()
        if not baseline.in_band:
            raise BaselineNotCleanError(
                f"Baseline not in band before {minimum.fault_type.value}: {baseline}"
            )

        pre_samples: list[SignatureSample] = []
        pre_steps = max(1, int(minimum.pre_onset_s / sample_interval_s))
        for _ in range(pre_steps):
            pre_samples.append(metrics.sample(sample_interval_s, disk_path))

        fault_samples: list[SignatureSample] = []
        aborted_reason: str | None = None
        met_at_ts: float | None = None

        controller.start(minimum.fault_type)
        try:
            max_steps = max(1, int(minimum.max_run_s / sample_interval_s))
            for _ in range(max_steps):
                sample = metrics.sample(sample_interval_s, disk_path)
                fault_samples.append(sample)

                if sample.disk_pct > SAFETY_DISK_PCT:
                    aborted_reason = f"aborted: safety limit disk {sample.disk_pct:.1f}% > {SAFETY_DISK_PCT}%"
                    break
                if sample.ram_pct > SAFETY_RAM_PCT:
                    aborted_reason = f"aborted: safety limit RAM {sample.ram_pct:.1f}% > {SAFETY_RAM_PCT}%"
                    break

                probe = evaluate_fault(minimum, pre_samples, fault_samples)
                if probe.status == "PASS":
                    if met_at_ts is None:
                        met_at_ts = sample.timestamp
                    elif sample.timestamp - met_at_ts >= tail_s:
                        break
        finally:
            try:
                controller.stop()
            finally:
                reset_runner.reset()

        results.append(
            evaluate_fault(
                minimum,
                pre_samples,
                fault_samples,
                aborted_reason=aborted_reason,
            )
        )

    return results
