"""Pure Linux metric verification parsers, tolerance checks, and reporting."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from mendro.collector.ports import RawReader

LOOPBACK_IFACES: frozenset[str] = frozenset({"lo", "lo0"})


class CommandRunner(Protocol):
    """Port for running allowlisted read-only OS metric commands."""

    def run(self, args: Sequence[str]) -> str:
        """Execute an allowlisted argument list and return stdout."""
        ...


class Sleeper(Protocol):
    """Port for sleeping between samples."""

    def sleep(self, seconds: float) -> None:
        """Sleep for the given duration in seconds."""
        ...


class BusyChild(Protocol):
    """Handle for a spawned busy child process."""

    @property
    def pid(self) -> int:
        """Return OS process ID of the spawned child."""
        ...

    def stop(self) -> None:
        """Terminate and wait for the child process."""
        ...


class ProcessSpawner(Protocol):
    """Port for spawning a bounded busy child process."""

    def start_busy_child(self, max_seconds: float) -> BusyChild:
        """Spawn a child process that burns CPU for at most max_seconds."""
        ...


@dataclass(frozen=True)
class VerifyTolerances:
    """Proposed metric comparison tolerances (confirm in VM)."""

    cpu_pct: float = 5.0  # proposal, confirm in VM
    ram_pct: float = 1.0  # proposal, confirm in VM
    disk_pct: float = 1.0  # proposal, confirm in VM


@dataclass(frozen=True)
class MetricComparison:
    """Comparison between a collector reading and a reference OS tool."""

    name: str
    collector_value: float
    reference_value: float
    delta: float
    tolerance: float | None
    passed: bool | None
    unit: str = "%"


@dataclass(frozen=True)
class OwnProcessDemoResult:
    """Result of the Linux own-process exclusion demonstration."""

    baseline_stored_cpu: float
    busy_stored_cpu: float
    busy_system_cpu: float
    child_pid: int
    excluded_pids: tuple[int, ...]
    children_errors: int
    passed: bool


@dataclass(frozen=True)
class VerifyReport:
    """Full metric verification and own-process demo report."""

    comparisons: tuple[MetricComparison, ...]
    own_process_demo: OwnProcessDemoResult

    @property
    def passed(self) -> bool:
        """Return True if all gated metrics and the own-process demo passed."""
        metrics_ok = all(c.passed is not False for c in self.comparisons)
        return metrics_ok and self.own_process_demo.passed


def parse_free_ram_pct(output: str) -> float:
    """Parse `free` output into RAM utilization percentage."""
    for line in output.splitlines():
        parts = line.split()
        if parts and parts[0].startswith("Mem:"):
            if len(parts) < 3:
                raise ValueError(f"Malformed Mem line in free output: {line!r}")
            total = float(parts[1])
            if total <= 0:
                raise ValueError(f"Non-positive total RAM in free output: {total}")
            if len(parts) >= 7:
                available = float(parts[6])
                return max(0.0, min(100.0, (total - available) / total * 100.0))
            used = float(parts[2])
            return max(0.0, min(100.0, used / total * 100.0))
    raise ValueError("Missing 'Mem:' line in free output")


def parse_df_disk_pct(output: str) -> float:
    """Parse `df -P <path>` output into disk usage percentage."""
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    if len(lines) < 2:
        raise ValueError(f"Expected header and data line in df output, got {len(lines)} lines")
    data_parts = lines[-1].split()
    for token in data_parts:
        if token.endswith("%"):
            return float(token[:-1])
    raise ValueError(f"No percentage column found in df output line: {lines[-1]!r}")


def parse_mpstat_cpu_busy_pct(output: str) -> float:
    """Parse `mpstat` output into busy CPU percentage (100 - %idle)."""
    candidates = [ln.strip() for ln in output.splitlines() if ln.strip()]
    target_line: str | None = None
    for ln in candidates:
        if ln.startswith("Average:") or " all " in f" {ln} ":
            target_line = ln
    if target_line is None:
        raise ValueError("Missing CPU summary line in mpstat output")
    parts = target_line.split()
    if len(parts) < 3:
        raise ValueError(f"Malformed mpstat summary line: {target_line!r}")
    idle = float(parts[-1])
    return max(0.0, min(100.0, 100.0 - idle))


def parse_proc_net_dev_bytes(output: str, exclude_ifaces: frozenset[str] = LOOPBACK_IFACES) -> int:
    """Parse `/proc/net/dev` into total non-loopback rx+tx bytes."""
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    if len(lines) < 3:
        raise ValueError("Expected at least 3 lines in /proc/net/dev output")
    total = 0
    for line in lines[2:]:
        if ":" not in line:
            continue
        iface_raw, rest = line.split(":", 1)
        iface = iface_raw.strip()
        if iface in exclude_ifaces:
            continue
        cols = rest.split()
        if len(cols) < 9:
            raise ValueError(f"Malformed /proc/net/dev row for {iface}: {line!r}")
        rx_bytes = int(cols[0])
        tx_bytes = int(cols[8])
        total += rx_bytes + tx_bytes
    return total


def compare_metric(
    name: str,
    collector_value: float,
    reference_value: float,
    tolerance: float | None,
    unit: str = "%",
) -> MetricComparison:
    """Compare a collector reading against a reference value."""
    delta = collector_value - reference_value
    passed: bool | None = None if tolerance is None else abs(delta) <= tolerance
    return MetricComparison(
        name=name,
        collector_value=collector_value,
        reference_value=reference_value,
        delta=delta,
        tolerance=tolerance,
        passed=passed,
        unit=unit,
    )


def run_verification(
    *,
    reader: RawReader,
    runner: CommandRunner,
    sleeper: Sleeper,
    spawner: ProcessSpawner,
    disk_path: str,
    tolerances: VerifyTolerances = VerifyTolerances(),
    sample_window_s: float = 2.0,
    excluded_pids_fn: Callable[[], Sequence[int]] | None = None,
    children_errors_fn: Callable[[], int] | None = None,
) -> VerifyReport:
    """Compare collector readings to standard Linux tools over the same window."""
    _ = sleeper  # mpstat <window> 1 provides the wall-clock window
    win_int = max(1, round(sample_window_s))

    reader.prime()
    ref_net_0 = parse_proc_net_dev_bytes(runner.run(["cat", "/proc/net/dev"]))
    raw_0 = reader.read()

    # mpstat <win_int> 1 and raw_1 cover the exact same window [t0, t0 + win_int]
    ref_cpu = parse_mpstat_cpu_busy_pct(runner.run(["mpstat", str(win_int), "1"]))
    raw_1 = reader.read()
    ref_net_1 = parse_proc_net_dev_bytes(runner.run(["cat", "/proc/net/dev"]))
    ref_ram = parse_free_ram_pct(runner.run(["free", "-b"]))
    ref_disk = parse_df_disk_pct(runner.run(["df", "-P", disk_path]))

    dt = float(win_int)
    collector_kbps = max(0.0, (raw_1.net_bytes_total - raw_0.net_bytes_total) / dt / 1000.0)
    ref_kbps = max(0.0, (ref_net_1 - ref_net_0) / dt / 1000.0)

    comparisons = (
        compare_metric("cpu_pct", raw_1.cpu_pct, ref_cpu, tolerances.cpu_pct, "%"),
        compare_metric("ram_pct", raw_1.ram_pct, ref_ram, tolerances.ram_pct, "%"),
        compare_metric("disk_pct", raw_1.disk_pct, ref_disk, tolerances.disk_pct, "%"),
        compare_metric("net_kbps", collector_kbps, ref_kbps, None, "KB/s"),
    )

    baseline_stored_cpu = raw_1.cpu_pct
    child = spawner.start_busy_child(20.0)
    try:
        # Discover and prime the newly spawned child PID before measuring the busy window
        reader.read()
        busy_sys_cpu = parse_mpstat_cpu_busy_pct(runner.run(["mpstat", str(win_int), "1"]))
        busy_raw = reader.read()
    finally:
        child.stop()

    excluded_pids = tuple(excluded_pids_fn()) if excluded_pids_fn is not None else ()
    children_errors = int(children_errors_fn()) if children_errors_fn is not None else 0

    demo_passed = (busy_sys_cpu - baseline_stored_cpu) > tolerances.cpu_pct and (
        busy_raw.cpu_pct - baseline_stored_cpu
    ) <= tolerances.cpu_pct
    own_demo = OwnProcessDemoResult(
        baseline_stored_cpu=baseline_stored_cpu,
        busy_stored_cpu=busy_raw.cpu_pct,
        busy_system_cpu=busy_sys_cpu,
        child_pid=child.pid,
        excluded_pids=excluded_pids,
        children_errors=children_errors,
        passed=demo_passed,
    )
    return VerifyReport(comparisons=comparisons, own_process_demo=own_demo)


def format_verify_report(report: VerifyReport) -> str:
    """Format verification results with 'VM output, pasted by developer' header."""
    lines = [
        "VM output, pasted by developer",
        f"{'Metric':<12} {'Collector':>10} {'Reference':>10} {'Delta':>10} {'Tol':>8}  Status",
        "-" * 68,
    ]
    for c in report.comparisons:
        tol_str = f"+/-{c.tolerance:.1f}" if c.tolerance is not None else "report"
        status_str = "INFO" if c.passed is None else ("PASS" if c.passed else "FAIL")
        lines.append(
            f"{c.name:<12} {c.collector_value:>9.2f}{c.unit[0]} "
            f"{c.reference_value:>9.2f}{c.unit[0]} {c.delta:>+9.2f} {tol_str:>8}  {status_str}"
        )

    demo = report.own_process_demo
    demo_status = "PASS" if demo.passed else "FAIL"
    pids_str = ", ".join(str(p) for p in demo.excluded_pids) if demo.excluded_pids else "none"
    lines.append("-" * 68)
    lines.append(
        f"Own-process exclusion: baseline_stored={demo.baseline_stored_cpu:.2f}%, "
        f"busy_stored={demo.busy_stored_cpu:.2f}%, "
        f"busy_system={demo.busy_system_cpu:.2f}% [{demo_status}]"
    )
    lines.append(
        f"Excluded PIDs (child={demo.child_pid}): [{pids_str}], "
        f"children_errors={demo.children_errors}"
    )
    return "\n".join(lines)
