"""CLI entrypoint for V1-7 signature check."""

from __future__ import annotations

import argparse
import signal
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from testbed.faults.labels import FaultType
from testbed.faults.runner import BaselineNotCleanError
from testbed.sandbox import SandboxGuard, guard_from_settings
from testbed.settings import TestbedSettings, load_settings
from testbed.signature.adapters import SignatureAdapters, build_real_signature_adapters
from testbed.signature.minimums import MINIMUMS_BY_FAULT, SIGNATURE_MINIMUMS
from testbed.signature.report import CSV_FILENAME, format_report_table, write_report_csv
from testbed.signature.runner import run_signature_check


def _build_adapters(
    settings: TestbedSettings, guard: SandboxGuard
) -> SignatureAdapters:
    """Construct real adapters (isolated for clean CLI testing)."""
    return build_real_signature_adapters(settings=settings, guard=guard)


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
    """CLI entrypoint for make signature-check."""
    parser = argparse.ArgumentParser(
        prog="python -m testbed.signature",
        description="Run accelerated fault signature checks against pre-onset baselines.",
    )
    parser.add_argument(
        "--only",
        choices=[ft.value for ft in FaultType],
        default=None,
        help="Run only the specified fault type.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the signature check plan and exit without executing.",
    )
    args = parser.parse_args(argv)

    selected = (
        (MINIMUMS_BY_FAULT[FaultType(args.only)],)
        if args.only is not None
        else SIGNATURE_MINIMUMS
    )

    settings = load_settings()
    guard = guard_from_settings(settings)
    guard.require_mounted()

    if args.dry_run:
        print("Dry run: V1-7 signature check plan")
        for m in selected:
            print(
                f"  - {m.fault_type.value}: pre={m.pre_onset_s}s, max_run={m.max_run_s}s, "
                f"metric={m.metric}, threshold={m.threshold} (proposal={m.proposal})"
            )
        return 0

    adapters = _build_adapters(settings, guard)
    prev_int, prev_term = _install_signal_handlers()
    try:
        results = run_signature_check(
            minimums=selected,
            metrics=adapters.metrics,
            controller=adapters.controller,
            reset_runner=adapters.reset_runner,
            disk_path=guard.resolve(settings.sandbox_root),
        )
    except BaselineNotCleanError as exc:
        print(f"Refused: {exc}")
        return 1
    except KeyboardInterrupt:
        print("Interrupted: active fault undone and sandbox reset.")
        return 130
    finally:
        _restore_signal_handlers(prev_int, prev_term)

    print(format_report_table(results))
    repo_root = Path(__file__).resolve().parent.parent.parent
    csv_path = write_report_csv(
        results, repo_root / "evaluation" / CSV_FILENAME, repo_root=repo_root
    )
    print(f"Wrote CSV report to {csv_path}")

    return 0 if all(r.status == "PASS" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
