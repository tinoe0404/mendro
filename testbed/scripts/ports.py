"""Protocols and allowlists for testbed operational scripts."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

ALLOWED_UNITS: frozenset[str] = frozenset(
    {
        "shopapp.service",
        "shopload.service",
        "postgresql.service",
    }
)


def validate_unit(unit: str) -> str:
    """Validate that a systemd unit name is on the explicit allowlist."""
    if unit not in ALLOWED_UNITS:
        allowed = ", ".join(sorted(ALLOWED_UNITS))
        raise ValueError(f"Disallowed unit '{unit}'. Allowed units: {allowed}")
    return unit


class ServiceControl(Protocol):
    """Port for controlling allowlisted systemd units."""

    def start(self, unit: str) -> None:
        """Start an allowlisted service."""
        ...

    def stop(self, unit: str) -> None:
        """Stop an allowlisted service."""
        ...

    def is_active(self, unit: str) -> bool:
        """Return True if an allowlisted service is active."""
        ...


class MetricsReader(Protocol):
    """Port for reading system CPU, RAM, and disk utilization."""

    def cpu_pct(self, window_s: float) -> float:
        """Read CPU busy percentage over the given sampling window."""
        ...

    def ram_pct(self) -> float:
        """Read RAM utilization percentage."""
        ...

    def disk_pct(self, path: Path) -> float:
        """Read disk utilization percentage for the filesystem containing path."""
        ...


class Clock(Protocol):
    """Port for reading wall-clock time."""

    def now(self) -> float:
        """Return current POSIX timestamp in seconds."""
        ...


class Sleeper(Protocol):
    """Port for sleeping."""

    def sleep(self, seconds: float) -> None:
        """Sleep for the given number of seconds."""
        ...
