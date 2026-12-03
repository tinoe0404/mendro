"""Fault lifecycle orchestration (start, stop, run) with label store."""

from __future__ import annotations

from collections.abc import Callable

from testbed.faults.faults import FaultAction
from testbed.faults.labels import Clock, FaultLabel, FaultMode, FaultType, LabelStore
from testbed.faults.ports import MetricsReader, Sleeper
from testbed.sandbox import SandboxGuard
from testbed.scripts.baseline import BaselineBand, verify_baseline
from testbed.settings import TestbedSettings


class ActiveFaultError(RuntimeError):
    """Raised when attempting to start a fault while another is active."""


class NoActiveFaultError(RuntimeError):
    """Raised when stopping a fault while none is active."""


class BaselineNotCleanError(RuntimeError):
    """Raised when baseline metrics are out of band before fault start."""


def find_active_run_id(store: LabelStore) -> str | None:
    """Return the run_id of any label with end_ts is None, or None."""
    for run_id in store.list_runs():
        label = store.load(run_id)
        if label.end_ts is None:
            return run_id
    return None


def start_fault(
    fault: FaultAction,
    settings: TestbedSettings,
    guard: SandboxGuard,
    store: LabelStore,
    clock: Clock,
    metrics: MetricsReader,
    sleeper: Sleeper,
    band: BaselineBand | None = None,
) -> FaultLabel:
    """Verify mount and baseline, ensure no active fault, write label, and apply fault."""
    guard.require_mounted()
    resolved_band = band if band is not None else BaselineBand()
    baseline = verify_baseline(
        metrics=metrics,
        sleeper=sleeper,
        disk_path=guard.resolve(settings.sandbox_root),
        band=resolved_band,
    )
    if not baseline.in_band:
        raise BaselineNotCleanError(
            "Refusing to start fault: baseline metrics are out of band "
            f"(cpu={baseline.cpu.value:.2f}%, ram={baseline.ram.value:.2f}%, "
            f"disk={baseline.disk.value:.2f}%)"
        )

    active = find_active_run_id(store)
    if active is not None:
        raise ActiveFaultError(f"Refusing to start fault: '{active}' is already active")

    run_id = f"{fault.fault_type.value}-{int(clock.time())}"
    label = store.start(
        run_id=run_id,
        fault_type=fault.fault_type,
        mode=FaultMode.ACCELERATED,
        params=fault.params,
    )
    try:
        fault.apply()
    except Exception:
        # Roll back partial fault activation and close label window before re-raising.
        try:
            fault.undo()
        finally:
            store.complete(run_id)
        raise
    return label


def stop_active_fault(
    store: LabelStore,
    fault_factory: Callable[[FaultType], FaultAction],
    *,
    extra_params: dict[str, int | float] | None = None,
) -> FaultLabel:
    """Undo the currently active fault and complete its label."""
    active = find_active_run_id(store)
    if active is None:
        raise NoActiveFaultError("no active fault")
    label = store.load(active)
    fault = fault_factory(label.fault_type)
    fault.undo()
    return store.complete(active, extra_params=extra_params)


def run_fault(
    fault: FaultAction,
    duration_s: int,
    settings: TestbedSettings,
    guard: SandboxGuard,
    store: LabelStore,
    clock: Clock,
    metrics: MetricsReader,
    sleeper: Sleeper,
    band: BaselineBand | None = None,
) -> FaultLabel:
    """Start a fault, wait duration_s, and always undo and complete the label."""
    label = start_fault(
        fault=fault,
        settings=settings,
        guard=guard,
        store=store,
        clock=clock,
        metrics=metrics,
        sleeper=sleeper,
        band=band,
    )
    try:
        sleeper.sleep(float(duration_s))
    finally:
        try:
            fault.undo()
        finally:
            completed = store.complete(label.run_id)
    return completed
