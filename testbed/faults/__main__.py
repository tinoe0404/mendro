"""CLI entrypoint for testbed fault injection scripts."""

from __future__ import annotations

import argparse
import signal
from collections.abc import Sequence
from typing import Any

from testbed.faults.adapters import FaultAdapters, build_real_adapters
from testbed.faults.faults import (
    ConfigErrorFault,
    DiskLogsFault,
    DiskTempFilesFault,
    FaultAction,
    MemoryLeakFault,
    ServiceDownFault,
)
from testbed.faults.labels import FaultType
from testbed.faults.runner import (
    ActiveFaultError,
    BaselineNotCleanError,
    NoActiveFaultError,
    run_fault,
    start_fault,
    stop_active_fault,
)
from testbed.sandbox import SandboxGuard, guard_from_settings
from testbed.scripts.baseline import BaselineBand
from testbed.settings import TestbedSettings, load_settings

MIN_DURATION_S = 1
MAX_DURATION_S = 3600


def _build_adapters(settings: TestbedSettings, guard: SandboxGuard) -> FaultAdapters:
    """Construct real adapters (isolated for clean CLI testing)."""
    return build_real_adapters(settings=settings, guard=guard)


def _fault_from_type(fault_type: FaultType, adapters: FaultAdapters) -> FaultAction:
    if fault_type == FaultType.DISK_TEMP_FILES:
        return DiskTempFilesFault(admin=adapters.admin, config=adapters.config)
    if fault_type == FaultType.DISK_LOGS:
        return DiskLogsFault(admin=adapters.admin)
    if fault_type == FaultType.MEMORY_LEAK:
        return MemoryLeakFault(admin=adapters.admin, config=adapters.config)
    if fault_type == FaultType.SERVICE_DOWN:
        return ServiceDownFault(admin=adapters.admin, services=adapters.services)
    if fault_type == FaultType.CONFIG_ERROR:
        return ConfigErrorFault(config=adapters.config)
    raise ValueError(f"Unsupported fault type: {fault_type}")


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    fault_choices = [ft.value for ft in FaultType]
    parser = argparse.ArgumentParser(
        prog="python -m testbed.faults",
        description="Start, stop, or run reversible testbed faults.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    stop_parser = subparsers.add_parser("stop", help="Stop the currently active fault.")
    stop_parser.add_argument(
        "--dry-run", action="store_true", help="Print planned steps only."
    )

    for ft_value in fault_choices:
        ft_parser = subparsers.add_parser(ft_value, help=f"Control fault '{ft_value}'.")
        ft_sub = ft_parser.add_subparsers(dest="action", required=True)

        start_p = ft_sub.add_parser("start", help="Start the fault.")
        start_p.add_argument(
            "--mode", required=True, choices=["accelerated", "realistic"]
        )
        start_p.add_argument(
            "--dry-run", action="store_true", help="Print planned steps only."
        )

        run_p = ft_sub.add_parser("run", help="Run the fault for --duration-s seconds.")
        run_p.add_argument(
            "--mode", required=True, choices=["accelerated", "realistic"]
        )
        run_p.add_argument("--duration-s", type=int, required=True)
        run_p.add_argument(
            "--dry-run", action="store_true", help="Print planned steps only."
        )

    return parser.parse_args(argv)


def _install_signal_handlers() -> tuple[Any, Any]:
    prev_int = signal.getsignal(signal.SIGINT)
    prev_term = signal.getsignal(signal.SIGTERM)

    def _raise_interrupt(_signum: int, _frame: Any) -> None:
        raise KeyboardInterrupt("Interrupted by signal")

    signal.signal(signal.SIGINT, _raise_interrupt)
    signal.signal(signal.SIGTERM, _raise_interrupt)
    return prev_int, prev_term


def _restore_signal_handlers(prev_int: Any, prev_term: Any) -> None:
    signal.signal(signal.SIGINT, prev_int)
    signal.signal(signal.SIGTERM, prev_term)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for testbed fault scripts."""
    args = _parse_args(argv)

    if args.command != "stop" and args.mode != "accelerated":
        print("Error: only --mode accelerated is supported in V1-6b.")
        return 1

    if (
        args.command != "stop"
        and args.action == "run"
        and not (MIN_DURATION_S <= args.duration_s <= MAX_DURATION_S)
    ):
        print(
            f"Error: --duration-s must be between {MIN_DURATION_S} and {MAX_DURATION_S}, "
            f"got {args.duration_s}."
        )
        return 1

    settings = load_settings()
    guard = guard_from_settings(settings)
    guard.require_mounted()

    if args.dry_run:
        if args.command == "stop":
            print("Dry run: stop active fault -> undo -> complete label")
        else:
            print(
                f"Dry run: {args.command} {args.action} (mode={args.mode}) -> "
                "baseline check -> start label -> apply"
            )
        return 0

    adapters = _build_adapters(settings, guard)

    if args.command == "stop":
        try:
            completed = stop_active_fault(
                store=adapters.store,
                fault_factory=lambda ft: _fault_from_type(ft, adapters),
            )
        except NoActiveFaultError:
            print("no active fault")
            return 1
        print(f"Stopped {completed.run_id} (end_ts={completed.end_ts})")
        return 0

    fault_type = FaultType(args.command)
    fault = _fault_from_type(fault_type, adapters)

    if args.action == "start":
        try:
            started = start_fault(
                fault=fault,
                settings=settings,
                guard=guard,
                store=adapters.store,
                clock=adapters.clock,
                metrics=adapters.metrics,
                sleeper=adapters.sleeper,
                band=BaselineBand(),
            )
        except (ActiveFaultError, BaselineNotCleanError) as exc:
            print(f"Refused: {exc}")
            return 1
        print(f"Started {started.run_id} (onset_ts={started.onset_ts})")
        return 0

    prev_int, prev_term = _install_signal_handlers()
    try:
        completed = run_fault(
            fault=fault,
            duration_s=args.duration_s,
            settings=settings,
            guard=guard,
            store=adapters.store,
            clock=adapters.clock,
            metrics=adapters.metrics,
            sleeper=adapters.sleeper,
            band=BaselineBand(),
        )
    except (ActiveFaultError, BaselineNotCleanError) as exc:
        print(f"Refused: {exc}")
        return 1
    except KeyboardInterrupt:
        print("Interrupted: fault undone and label completed.")
        return 130
    finally:
        _restore_signal_handlers(prev_int, prev_term)

    print(f"Completed {completed.run_id} (end_ts={completed.end_ts})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
