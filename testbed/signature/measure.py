"""Pure measurement and signature evaluation functions."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from testbed.faults.labels import FaultType
from testbed.signature.minimums import SignatureMinimum
from testbed.signature.ports import SignatureSample

Status = Literal["PASS", "FAIL", "ABORTED"]


@dataclass(frozen=True)
class SignatureResult:
    """Structured signature check result for one fault."""

    fault_type: FaultType
    status: Status
    measured_summary: str
    threshold_summary: str
    pre_window_s: float
    fault_window_s: float
    cpu_visibility_note: str | None
    reason: str


def pre_onset_mean(
    samples: Sequence[SignatureSample], target_window_s: float
) -> tuple[SignatureSample, float]:
    """Compute mean over up to target_window_s of samples, returning (mean, actual_window_s)."""
    if not samples:
        raise ValueError("pre_onset_mean requires at least one sample")
    end_ts = samples[-1].timestamp
    window = [s for s in samples if end_ts - s.timestamp <= target_window_s]
    if not window:
        window = [samples[-1]]
    n = float(len(window))
    actual_window_s = max(0.0, window[-1].timestamp - window[0].timestamp)
    mean = SignatureSample(
        timestamp=end_ts,
        cpu_pct=sum(s.cpu_pct for s in window) / n,
        ram_pct=sum(s.ram_pct for s in window) / n,
        disk_pct=sum(s.disk_pct for s in window) / n,
        cs_per_s=sum(s.cs_per_s for s in window) / n,
    )
    return mean, actual_window_s


def linear_slope_per_min(points: Sequence[tuple[float, float]]) -> float:
    """Compute least-squares linear slope in units per minute."""
    if len(points) < 2:
        return 0.0
    t0 = points[0][0]
    xs = [t - t0 for t, _ in points]
    ys = [y for _, y in points]
    n = float(len(xs))
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom <= 0.0:
        return 0.0
    numer = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    return (numer / denom) * 60.0


def sustained_duration_s(
    samples: Sequence[SignatureSample],
    predicate: Callable[[SignatureSample], bool],
) -> float:
    """Return the longest contiguous duration (seconds) where predicate holds."""
    best = 0.0
    start_ts: float | None = None
    for s in samples:
        if predicate(s):
            if start_ts is None:
                start_ts = s.timestamp
            best = max(best, s.timestamp - start_ts)
        else:
            start_ts = None
    return best


def _has_sustained_disk_growth(
    samples: Sequence[SignatureSample], min_rate_per_min: float, min_duration_s: float
) -> tuple[bool, float]:
    """Check if any contiguous sub-window >= min_duration_s has slope >= min_rate_per_min."""
    if len(samples) < 2:
        return False, 0.0
    full_points = [(s.timestamp, s.disk_pct) for s in samples]
    overall_rate = linear_slope_per_min(full_points)

    best_rate = overall_rate
    for i in range(len(samples)):
        for j in range(i + 1, len(samples)):
            span = samples[j].timestamp - samples[i].timestamp
            if span >= min_duration_s:
                rate = linear_slope_per_min(full_points[i : j + 1])
                best_rate = max(best_rate, rate)
                if rate >= min_rate_per_min:
                    return True, rate
    return False, best_rate


def evaluate_fault(
    minimum: SignatureMinimum,
    pre_samples: Sequence[SignatureSample],
    fault_samples: Sequence[SignatureSample],
    aborted_reason: str | None = None,
) -> SignatureResult:
    """Evaluate one fault run against its SignatureMinimum."""
    pre_mean, pre_window_s = pre_onset_mean(pre_samples, float(minimum.pre_onset_s))
    fault_window_s = (
        max(0.0, fault_samples[-1].timestamp - fault_samples[0].timestamp)
        if len(fault_samples) >= 2
        else 0.0
    )

    if aborted_reason is not None:
        return SignatureResult(
            fault_type=minimum.fault_type,
            status="ABORTED",
            measured_summary="aborted",
            threshold_summary=f"{minimum.metric} >= {minimum.threshold}",
            pre_window_s=pre_window_s,
            fault_window_s=fault_window_s,
            cpu_visibility_note=None,
            reason=aborted_reason,
        )

    if not fault_samples:
        return SignatureResult(
            fault_type=minimum.fault_type,
            status="FAIL",
            measured_summary="no fault samples",
            threshold_summary=f"{minimum.metric} >= {minimum.threshold}",
            pre_window_s=pre_window_s,
            fault_window_s=0.0,
            cpu_visibility_note=None,
            reason="no samples collected",
        )

    ft = minimum.fault_type
    if ft in (FaultType.DISK_TEMP_FILES, FaultType.DISK_LOGS):
        sustained_ok, rate = _has_sustained_disk_growth(
            fault_samples, minimum.threshold, minimum.min_duration_s
        )
        max_disk = max(s.disk_pct for s in fault_samples)
        reached_90 = (
            minimum.secondary_threshold is not None
            and max_disk >= minimum.secondary_threshold
        )
        passed = sustained_ok or reached_90
        thr = f">={minimum.threshold:.1f}/min for {int(minimum.min_duration_s)}s"
        if minimum.secondary_threshold is not None:
            thr += f" OR disk>={minimum.secondary_threshold:.0f}%"
        return SignatureResult(
            fault_type=ft,
            status="PASS" if passed else "FAIL",
            measured_summary=f"growth={rate:.2f}/min, max_disk={max_disk:.1f}%",
            threshold_summary=thr,
            pre_window_s=pre_window_s,
            fault_window_s=fault_window_s,
            cpu_visibility_note=None,
            reason="ok" if passed else "disk growth/level below minimum",
        )

    if ft == FaultType.MEMORY_LEAK:
        max_ram = max(s.ram_pct for s in fault_samples)
        delta_ram = max_ram - pre_mean.ram_pct
        passed = delta_ram >= minimum.threshold
        return SignatureResult(
            fault_type=ft,
            status="PASS" if passed else "FAIL",
            measured_summary=f"ram_delta={delta_ram:+.2f}pts (max={max_ram:.1f}%)",
            threshold_summary=f"ram_delta>={minimum.threshold:.1f}pts",
            pre_window_s=pre_window_s,
            fault_window_s=fault_window_s,
            cpu_visibility_note=None,
            reason="ok" if passed else "RAM delta below minimum",
        )

    if ft == FaultType.SERVICE_DOWN:
        dur = sustained_duration_s(
            fault_samples,
            lambda s: abs(s.cpu_pct - pre_mean.cpu_pct) >= minimum.threshold,
        )
        max_abs_delta = max(abs(s.cpu_pct - pre_mean.cpu_pct) for s in fault_samples)
        passed = dur >= minimum.min_duration_s
        return SignatureResult(
            fault_type=ft,
            status="PASS" if passed else "FAIL",
            measured_summary=f"|cpu_delta|_max={max_abs_delta:.1f}pts, dur={dur:.0f}s",
            threshold_summary=f"|cpu_delta|>={minimum.threshold:.0f}pts for {int(minimum.min_duration_s)}s",
            pre_window_s=pre_window_s,
            fault_window_s=fault_window_s,
            cpu_visibility_note=None,
            reason="ok" if passed else "CPU change duration below minimum",
        )

    # CONFIG_ERROR
    max_cpu_delta = max(s.cpu_pct - pre_mean.cpu_pct for s in fault_samples)
    min_cs = min(s.cs_per_s for s in fault_samples)
    cs_ratio = (pre_mean.cs_per_s / min_cs) if min_cs > 0 else float("inf")
    cpu_ok = max_cpu_delta >= minimum.threshold
    cs_ok = (
        minimum.secondary_threshold is not None
        and cs_ratio >= minimum.secondary_threshold
    )
    passed = cpu_ok or cs_ok
    vis_note = (
        f"config_error cpu_pct alone >= {minimum.threshold:.0f}pts: "
        f"{'YES' if cpu_ok else 'NO'} (max_cpu_delta={max_cpu_delta:+.2f}pts)"
    )
    return SignatureResult(
        fault_type=ft,
        status="PASS" if passed else "FAIL",
        measured_summary=f"cpu_delta={max_cpu_delta:+.1f}pts, cs_ratio={cs_ratio:.1f}x",
        threshold_summary=f"cpu>={minimum.threshold:.0f}pts OR cs_down>={minimum.secondary_threshold:.0f}x",
        pre_window_s=pre_window_s,
        fault_window_s=fault_window_s,
        cpu_visibility_note=vis_note,
        reason="ok" if passed else "neither CPU nor cs ratio met minimum",
    )
