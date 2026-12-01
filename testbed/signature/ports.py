"""Ports and sample types for the signature check runner."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from testbed.faults.labels import FaultType
from testbed.scripts.baseline import BaselineCheckResult


@dataclass(frozen=True)
class SignatureSample:
    """Single point-in-time system measurement."""

    timestamp: float
    cpu_pct: float
    ram_pct: float
    disk_pct: float
    cs_per_s: float


class MetricsSource(Protocol):
    """Port for sampling system metrics over an interval."""

    def sample(self, interval_s: float, disk_path: Path) -> SignatureSample:
        """Sample CPU, RAM, disk, and context switches/sec over interval_s."""
        ...


class FaultController(Protocol):
    """Port for starting and stopping a fault."""

    def start(self, fault_type: FaultType) -> None:
        """Start the specified fault in accelerated mode."""
        ...

    def stop(self) -> None:
        """Stop and undo the currently active fault (no-op if none active)."""
        ...


class ResetRunner(Protocol):
    """Port for resetting the sandbox and verifying the baseline band."""

    def reset(self) -> BaselineCheckResult:
        """Execute reset and return the baseline check result."""
        ...
