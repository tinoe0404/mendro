"""CLI entrypoint for V2-2 Linux metric verification (VM only)."""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from typing import Any

from mendro.collector.own_processes import OwnProcessSet
from mendro.collector.reader import PsutilReader
from mendro.collector.verify import (
    BusyChild,
    VerifyTolerances,
    format_verify_report,
    run_verification,
)

ALLOWED_COMMAND_BINARIES: frozenset[str] = frozenset({"free", "df", "mpstat", "cat"})
MAX_CHILD_SECONDS = 20.0


def validate_allowed_command(args: Sequence[str]) -> list[str]:
    """Validate an argument list against the fixed read-only tool allowlist."""
    if not args:
        raise ValueError("Command argument list must not be empty")
    cmd = list(args)
    binary = cmd[0]
    if binary not in ALLOWED_COMMAND_BINARIES:
        raise ValueError(f"Disallowed command binary: {binary!r}")
    if binary == "cat" and cmd != ["cat", "/proc/net/dev"]:
        raise ValueError(f"cat is allowed only for /proc/net/dev, got {cmd!r}")
    return cmd


class SubprocessCommandRunner:
    """CommandRunner executing allowlisted argument lists with shell=False."""

    def __init__(self, run_fn: Callable[..., Any] = subprocess.run) -> None:
        self._run_fn = run_fn

    def run(self, args: Sequence[str]) -> str:
        """Run an allowlisted command and return stdout."""
        cmd = validate_allowed_command(args)
        result = self._run_fn(cmd, check=True, capture_output=True, text=True, shell=False)
        return str(result.stdout)


class _SystemSleeper:
    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class _SubprocessBusyChild:
    def __init__(self, proc: subprocess.Popen[bytes]) -> None:
        self._proc = proc

    @property
    def pid(self) -> int:
        return self._proc.pid

    def stop(self) -> None:
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=2.0)


class BusyChildSpawner:
    """Spawns a single bounded CPU-burning Python child process (max 20 s)."""

    def start_busy_child(self, max_seconds: float) -> BusyChild:
        """Spawn a child process capped at MAX_CHILD_SECONDS."""
        capped = min(max(0.1, max_seconds), MAX_CHILD_SECONDS)
        code = (
            "import time; "
            f"end = time.monotonic() + {capped:.1f}; "
            "x = 0\n"
            "while time.monotonic() < end:\n"
            "    x = (x + 1) & 0xFFFF\n"
        )
        proc = subprocess.Popen([sys.executable, "-c", code])
        return _SubprocessBusyChild(proc)


def main(argv: Sequence[str] | None = None, platform_system: str | None = None) -> int:
    """CLI entrypoint for `make verify-metrics` (refuses on non-Linux)."""
    parser = argparse.ArgumentParser(
        prog="python -m mendro.collector.verify_cli",
        description="Verify collector readings against standard Linux tools.",
    )
    parser.add_argument(
        "--disk-path",
        default="/sandbox",
        help="Disk path to verify (default: /sandbox).",
    )
    args = parser.parse_args(argv)

    os_name = platform_system if platform_system is not None else platform.system()
    if os_name != "Linux":
        print(f"Refusing to run: make verify-metrics requires Linux (current OS: {os_name}).")
        return 1

    own = OwnProcessSet()
    reader = PsutilReader(disk_path=args.disk_path, own=own)
    report = run_verification(
        reader=reader,
        runner=SubprocessCommandRunner(),
        sleeper=_SystemSleeper(),
        spawner=BusyChildSpawner(),
        disk_path=args.disk_path,
        tolerances=VerifyTolerances(),
        excluded_pids_fn=lambda: own.excluded_pids,
        children_errors_fn=lambda: own.children_errors,
    )
    print(format_verify_report(report))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
