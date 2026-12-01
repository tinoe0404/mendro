"""CLI entry point for the load generator.

Importing this module has NO side effects: no client built, no signal
handlers installed, no argument parsing at import time.
"""

from __future__ import annotations

import argparse
import signal
import sys
import time

from testbed.load.client import HttpxClient, _validate_loopback_url
from testbed.load.executor import ThreadExecutor
from testbed.load.planner import LoadPlanner
from testbed.load.profile import LoadProfile
from testbed.load.runner import LoadRunner, compute_error_rate, format_summary
from testbed.sandbox import SandboxError, guard_from_settings


def main(argv: list[str]) -> int:
    """Entry point for the load generator CLI.

    Order: parse args → mount guard → validate URL → build client →
    install signal handlers → run.
    """
    parser = argparse.ArgumentParser(
        prog="testbed.load",
        description="Seeded deterministic load generator for the shop app.",
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Base URL of the shop app (default: http://127.0.0.1:8000)",
    )
    parser.add_argument("--seed", type=int, default=42, help="RNG seed")
    parser.add_argument(
        "--base-rps", type=float, default=5.0, help="Base requests per second"
    )
    parser.add_argument(
        "--duration-s",
        type=float,
        required=True,
        help="Run duration in seconds (required)",
    )
    parser.add_argument(
        "--export-per-min",
        type=float,
        default=2.0,
        help="Export requests per minute",
    )
    parser.add_argument(
        "--max-requests-per-step",
        type=int,
        default=50,
        help="Per-step request cap",
    )
    parser.add_argument(
        "--tick-s",
        type=float,
        default=0.25,
        help="Tick interval in seconds (default: 0.25)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Worker concurrency (1..8, default: 4)",
    )

    args = parser.parse_args(argv)

    if not (1 <= args.workers <= 8):
        print(
            f"Invalid --workers: {args.workers}. Must be between 1 and 8.",
            file=sys.stderr,
        )
        return 2

    # 1. Mount guard BEFORE building any client
    guard = guard_from_settings()
    try:
        guard.require_mounted()
    except SandboxError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    # 2. Validate URL and build client
    try:
        _validate_loopback_url(args.base_url)
    except ValueError as exc:
        print(f"Invalid base URL: {exc}", file=sys.stderr)
        return 1

    profile = LoadProfile(
        seed=args.seed,
        base_rps=args.base_rps,
        export_per_min=args.export_per_min,
        max_requests_per_step=args.max_requests_per_step,
    )
    planner = LoadPlanner(profile)

    client = HttpxClient(args.base_url)
    executor = ThreadExecutor(args.workers)

    class SystemClock:
        def time(self) -> float:
            return time.monotonic()

    class SystemSleeper:
        def sleep(self, seconds: float) -> None:
            time.sleep(seconds)

    runner = LoadRunner(
        planner=planner,
        client=client,
        clock=SystemClock(),
        sleeper=SystemSleeper(),
        tick_s=args.tick_s,
        executor=executor,
    )

    # 3. Install signal handlers (inside main() only)
    def _handle_signal(signum: int, frame: object) -> None:
        runner.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    # 4. Setup and run
    runner.setup()
    summary = runner.run(max_duration_s=args.duration_s)

    print(format_summary(summary))

    client.close()
    executor.shutdown()

    if compute_error_rate(summary) > 0.5:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
