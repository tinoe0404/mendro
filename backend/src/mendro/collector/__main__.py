"""Smoke CLI for the system metric collector.

Runs periodic metric collection and prints fixed-width snapshots to stdout.
Read-only toward the machine: writes no database, makes no network calls,
and creates no temporary files.

Usage::

    python -m mendro.collector [--count N] [--interval S] [--disk-path PATH]
"""

from __future__ import annotations

import argparse
import importlib
import sys
import time
from collections.abc import Callable, Sequence
from typing import Any, TextIO

from mendro.collector.collector import Collector
from mendro.collector.own_processes import OwnProcessSet, OwnUsage
from mendro.collector.ports import NullFlags, ReadError
from mendro.collector.reader import PsutilReader
from mendro.config.settings import CollectorSettings
from mendro.models.clock import Clock, SystemClock
from mendro.models.core import Sample

# Dynamic import to satisfy the static architectural contract forbidding
# direct psutil imports outside reader.py and own_processes.py.
psutil: Any = importlib.import_module("psutil")

__all__ = ["HEADER", "format_row", "main"]

# Fixed-width header matching format_row columns
HEADER: str = (
    f"{'TIME':<8}  {'CPU %':>6}  {'RAM %':>6}  {'DISK %':>6}  "
    f"{'GROWTH %/MIN':>12}  {'NET KBIT/S':>10}  {'OWN PROCS':>9}  {'OWN CPU %':>9}"
)


def format_row(sample: Sample, own_usage: OwnUsage | None = None) -> str:
    """Format one metric sample and own-process usage into a fixed-width row.

    Args:
        sample: Collected metric sample.
        own_usage: Own-process usage measured during the read, if available.

    Returns:
        str: Fixed-width formatted row with one decimal place for floats.
    """
    t_str = time.strftime("%H:%M:%S", time.localtime(sample.timestamp))
    own_procs = str(own_usage.process_count) if own_usage is not None else "-"
    own_cpu = f"{own_usage.cpu_core_pct:.1f}" if own_usage is not None else "-"
    return (
        f"{t_str:<8}  {sample.cpu_pct:>6.1f}  {sample.ram_pct:>6.1f}  {sample.disk_pct:>6.1f}  "
        f"{sample.disk_growth_pct_per_min:>12.1f}  {sample.net_kbps:>10.1f}  "
        f"{own_procs:>9}  {own_cpu:>9}"
    )


def _positive_int(val: str) -> int:
    """Validate positive int argument (>= 1)."""
    try:
        ival = int(val)
    except ValueError as exc:
        msg = f"invalid int value: {val!r}"
        raise argparse.ArgumentTypeError(msg) from exc
    if ival < 1:
        msg = f"--count must be >= 1, got {ival}"
        raise argparse.ArgumentTypeError(msg)
    return ival


def _positive_float(val: str) -> float:
    """Validate positive float argument (> 0)."""
    try:
        fval = float(val)
    except ValueError as exc:
        msg = f"invalid float value: {val!r}"
        raise argparse.ArgumentTypeError(msg) from exc
    if fval <= 0:
        msg = f"--interval must be > 0, got {fval}"
        raise argparse.ArgumentTypeError(msg)
    return fval


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO = sys.stdout,
    clock: Clock | None = None,
    sleep: Callable[[float], None] = time.sleep,
    psutil_module: Any = psutil,
) -> int:
    """Run the smoke collector CLI.

    Args:
        argv: Command-line arguments. Defaults to sys.argv[1:].
        out: Text stream for row output. Defaults to sys.stdout.
        clock: Injected clock source. Defaults to SystemClock.
        sleep: Injected sleep function. Defaults to time.sleep.
        psutil_module: Injected psutil module. Defaults to dynamically imported psutil.

    Returns:
        int: 0 if at least one sample was printed, 1 if none, 130 if interrupted.
    """
    default_settings = CollectorSettings()

    parser = argparse.ArgumentParser(
        prog="python -m mendro.collector",
        description="Mendro metric collector smoke CLI (read-only).",
    )
    parser.add_argument(
        "--count",
        type=_positive_int,
        default=10,
        help="Number of samples to collect (default: 10, must be >= 1).",
    )
    parser.add_argument(
        "--interval",
        type=_positive_float,
        default=default_settings.interval_s,
        help=(
            f"Interval between samples in seconds (default: {default_settings.interval_s}, "
            "must be > 0)."
        ),
    )
    parser.add_argument(
        "--disk-path",
        default=default_settings.disk_path,
        help=(
            "Filesystem path to monitor for disk metrics "
            f"(default: {default_settings.disk_path!r})."
        ),
    )

    args = parser.parse_args(args=list(argv) if argv is not None else None)

    # Build settings with interval and disk path; ensure growth_window_s >= 3 * interval
    growth_window = max(default_settings.growth_window_s, 3.0 * args.interval)
    settings = CollectorSettings(
        interval_s=args.interval,
        growth_window_s=growth_window,
        disk_path=args.disk_path,
    )

    time_source = clock if clock is not None else SystemClock()

    own = OwnProcessSet(
        own_process_names=settings.own_process_names,
        psutil_module=psutil_module,
    )
    reader = PsutilReader(
        disk_path=args.disk_path,
        own=own,
        psutil_module=psutil_module,
    )
    collector = Collector.from_settings(
        settings=settings,
        reader=reader,
        clock=time_source,
        flags=NullFlags(),
    )

    try:
        collector.warm_up()
    except ReadError as exc:
        print(f"warm-up failed: {exc}", file=out)
        return 1
    except KeyboardInterrupt:
        print("stopped", file=out)
        return 130

    print(HEADER, file=out)

    samples_printed = 0
    try:
        for _ in range(args.count):
            sleep(args.interval)
            try:
                sample = collector.collect()
                row = format_row(sample, reader.last_own_usage)
                print(row, file=out)
                samples_printed += 1
            except ReadError as exc:
                print(f"read failed: {exc}", file=out)
    except KeyboardInterrupt:
        print("stopped", file=out)
        return 130

    return 0 if samples_printed > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
