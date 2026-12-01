"""Real OS/testbed adapters for signature-check (constructed only in main)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import psutil

from testbed.faults.__main__ import _fault_from_type
from testbed.faults.adapters import FaultAdapters, build_real_adapters
from testbed.faults.labels import FaultType
from testbed.faults.runner import NoActiveFaultError, start_fault, stop_active_fault
from testbed.sandbox import SandboxGuard
from testbed.scripts.baseline import BaselineBand, BaselineCheckResult
from testbed.scripts.reset import execute_reset, plan_reset, scan_cleanup_dirs
from testbed.settings import TestbedSettings
from testbed.signature.ports import (
    FaultController,
    MetricsSource,
    ResetRunner,
    SignatureSample,
)


class PsutilMetricsSource:
    """MetricsSource backed by psutil (CPU over interval, ctx_switches delta)."""

    def __init__(self) -> None:
        self._last_cs: int | None = None
        self._last_ts: float | None = None

    def sample(self, interval_s: float, disk_path: Path) -> SignatureSample:
        """Sample CPU over interval_s, RAM, disk, and context switches/sec."""
        if self._last_cs is None:
            self._last_cs = int(psutil.cpu_stats().ctx_switches)
            self._last_ts = time.time()

        cpu = float(psutil.cpu_percent(interval=interval_s))
        now = time.time()
        ram = float(psutil.virtual_memory().percent)
        disk = float(psutil.disk_usage(str(disk_path)).percent)
        cur_cs = int(psutil.cpu_stats().ctx_switches)

        dt = max(1e-6, now - (self._last_ts or now))
        cs_per_s = max(0.0, float(cur_cs - self._last_cs) / dt)
        self._last_cs = cur_cs
        self._last_ts = now

        return SignatureSample(
            timestamp=now,
            cpu_pct=cpu,
            ram_pct=ram,
            disk_pct=disk,
            cs_per_s=cs_per_s,
        )


class RealFaultController:
    """FaultController delegating to testbed.faults.runner start/stop."""

    def __init__(
        self,
        settings: TestbedSettings,
        guard: SandboxGuard,
        adapters: FaultAdapters,
    ) -> None:
        self._settings = settings
        self._guard = guard
        self._adapters = adapters

    def start(self, fault_type: FaultType) -> None:
        """Start fault_type in accelerated mode."""
        fault = _fault_from_type(fault_type, self._adapters)
        start_fault(
            fault=fault,
            settings=self._settings,
            guard=self._guard,
            store=self._adapters.store,
            clock=self._adapters.clock,
            metrics=self._adapters.metrics,
            sleeper=self._adapters.sleeper,
            band=BaselineBand(),
        )

    def stop(self) -> None:
        """Undo and complete the active fault; no-op if none active."""
        try:
            stop_active_fault(
                store=self._adapters.store,
                fault_factory=lambda ft: _fault_from_type(ft, self._adapters),
            )
        except NoActiveFaultError:
            return


class RealResetRunner:
    """ResetRunner delegating to testbed.scripts.reset."""

    def __init__(
        self,
        settings: TestbedSettings,
        guard: SandboxGuard,
        adapters: FaultAdapters,
    ) -> None:
        self._settings = settings
        self._guard = guard
        self._adapters = adapters

    def reset(self) -> BaselineCheckResult:
        """Plan and execute sandbox reset and return baseline check result."""
        listing = scan_cleanup_dirs(self._settings)
        plan = plan_reset(self._settings, listing)
        return execute_reset(
            plan=plan,
            settings=self._settings,
            guard=self._guard,
            services=self._adapters.services,
            metrics=self._adapters.metrics,
            sleeper=self._adapters.sleeper,
            band=BaselineBand(),
        )


@dataclass(frozen=True)
class SignatureAdapters:
    """Bundle of real adapters for signature-check."""

    metrics: MetricsSource
    controller: FaultController
    reset_runner: ResetRunner


def build_real_signature_adapters(
    settings: TestbedSettings, guard: SandboxGuard
) -> SignatureAdapters:
    """Construct real adapters (call only after SandboxGuard.require_mounted)."""
    fault_adapters = build_real_adapters(settings=settings, guard=guard)
    return SignatureAdapters(
        metrics=PsutilMetricsSource(),
        controller=RealFaultController(settings, guard, fault_adapters),
        reset_runner=RealResetRunner(settings, guard, fault_adapters),
    )
