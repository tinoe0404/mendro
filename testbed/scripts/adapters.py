"""Real OS adapters for testbed operational scripts."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psutil

from testbed.scripts.ports import validate_unit

SubprocessRunner = Callable[..., subprocess.CompletedProcess[str]]


class SystemdServiceControl:
    """Systemd service control via sudo -n /usr/bin/systemctl with argument lists."""

    def __init__(self, runner: SubprocessRunner = subprocess.run) -> None:
        self._runner = runner

    def _run_systemctl(
        self, verb: str, unit: str, *, check: bool
    ) -> subprocess.CompletedProcess[str]:
        valid_unit = validate_unit(unit)
        cmd = ["sudo", "-n", "/usr/bin/systemctl", verb, valid_unit]
        return self._runner(
            cmd, check=check, capture_output=True, text=True, shell=False
        )

    def start(self, unit: str) -> None:
        """Start an allowlisted systemd unit."""
        self._run_systemctl("start", unit, check=True)

    def stop(self, unit: str) -> None:
        """Stop an allowlisted systemd unit."""
        self._run_systemctl("stop", unit, check=True)

    def is_active(self, unit: str) -> bool:
        """Return True when systemctl is-active reports active."""
        result = self._run_systemctl("is-active", unit, check=False)
        return result.returncode == 0 and result.stdout.strip() == "active"


class PsutilMetricsReader:
    """System metrics reader backed by psutil."""

    def cpu_pct(self, window_s: float) -> float:
        """Sample CPU busy percentage over window_s."""
        return float(psutil.cpu_percent(interval=window_s))

    def ram_pct(self) -> float:
        """Return current RAM utilization percentage."""
        return float(psutil.virtual_memory().percent)

    def disk_pct(self, path: Path) -> float:
        """Return disk utilization percentage for path."""
        return float(psutil.disk_usage(str(path)).percent)


class SystemClock:
    """Wall-clock adapter using time.time()."""

    def now(self) -> float:
        """Return current POSIX timestamp in seconds."""
        return time.time()


class SystemSleeper:
    """Sleeper adapter using time.sleep()."""

    def sleep(self, seconds: float) -> None:
        """Sleep for the requested duration."""
        time.sleep(seconds)


def build_real_adapters() -> tuple[
    SystemdServiceControl, PsutilMetricsReader, SystemSleeper
]:
    """Construct real OS adapters (call only after SandboxGuard.require_mounted)."""
    _: Any = None  # keeps module free of import-time side effects
    return SystemdServiceControl(), PsutilMetricsReader(), SystemSleeper()
