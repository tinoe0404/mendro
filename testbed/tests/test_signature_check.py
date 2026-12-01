"""Tests for V1-7 signature check: minimums, measure, runner, report, and CLI."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest

from testbed.faults.labels import FaultType
from testbed.faults.runner import BaselineNotCleanError
from testbed.sandbox import SandboxGuard, SandboxNotMounted
from testbed.scripts.baseline import BaselineCheckResult, MetricCheckResult
from testbed.signature.__main__ import main
from testbed.signature.measure import (
    evaluate_fault,
    linear_slope_per_min,
    pre_onset_mean,
)
from testbed.signature.minimums import MINIMUMS_BY_FAULT, SIGNATURE_MINIMUMS
from testbed.signature.ports import SignatureSample
from testbed.signature.report import format_report_table, write_report_csv
from testbed.signature.runner import run_signature_check


def _sample(
    ts: float,
    cpu: float = 25.0,
    ram: float = 4.0,
    disk: float = 53.0,
    cs: float = 80_000.0,
) -> SignatureSample:
    return SignatureSample(
        timestamp=ts,
        cpu_pct=cpu,
        ram_pct=ram,
        disk_pct=disk,
        cs_per_s=cs,
    )


def _baseline_ok() -> BaselineCheckResult:
    return BaselineCheckResult(
        cpu=MetricCheckResult("cpu_pct", 25.0, 20.0, 32.0, True),
        ram=MetricCheckResult("ram_pct", 4.0, 1.0, 60.0, True),
        disk=MetricCheckResult("disk_pct", 53.0, 40.0, 60.0, True),
        attempts=1,
    )


def _baseline_bad() -> BaselineCheckResult:
    return BaselineCheckResult(
        cpu=MetricCheckResult("cpu_pct", 90.0, 20.0, 32.0, False),
        ram=MetricCheckResult("ram_pct", 4.0, 1.0, 60.0, True),
        disk=MetricCheckResult("disk_pct", 53.0, 40.0, 60.0, True),
        attempts=3,
    )


class FakeSleeper:
    def __init__(self) -> None:
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


class FakeMetricsSource:
    def __init__(
        self,
        samples: list[SignatureSample] | None = None,
        raise_on_call: int | None = None,
        raise_exc: BaseException | None = None,
    ) -> None:
        self._samples = list(samples or [])
        self._idx = 0
        self._raise_on_call = raise_on_call
        self._raise_exc = raise_exc or RuntimeError("metrics failure")

    def sample(self, interval_s: float, disk_path: Path) -> SignatureSample:
        _ = interval_s, disk_path
        self._idx += 1
        if self._raise_on_call is not None and self._idx == self._raise_on_call:
            raise self._raise_exc
        if self._idx - 1 < len(self._samples):
            return self._samples[self._idx - 1]
        return self._samples[-1]


class FakeFaultController:
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []
        self.active: FaultType | None = None

    def start(self, fault_type: FaultType) -> None:
        self.events.append(("start", fault_type.value))
        self.active = fault_type

    def stop(self) -> None:
        if self.active is not None:
            self.events.append(("stop", self.active.value))
            self.active = None


class FakeResetRunner:
    def __init__(self, results: list[BaselineCheckResult] | None = None) -> None:
        self.calls = 0
        self._results = list(results or [_baseline_ok()])

    def reset(self) -> BaselineCheckResult:
        self.calls += 1
        idx = min(self.calls - 1, len(self._results) - 1)
        return self._results[idx]


# --- Minimums tests ---


def test_minimums_table_has_five_proposals() -> None:
    assert len(SIGNATURE_MINIMUMS) == 5
    assert [m.fault_type for m in SIGNATURE_MINIMUMS] == [
        FaultType.DISK_TEMP_FILES,
        FaultType.DISK_LOGS,
        FaultType.MEMORY_LEAK,
        FaultType.SERVICE_DOWN,
        FaultType.CONFIG_ERROR,
    ]
    assert all(m.proposal is True for m in SIGNATURE_MINIMUMS)
    with pytest.raises(FrozenInstanceError):
        SIGNATURE_MINIMUMS[0].threshold = 99.0  # type: ignore[misc]
    assert MINIMUMS_BY_FAULT[FaultType.MEMORY_LEAK].threshold == 10.0


# --- Measure tests ---


def test_linear_slope_per_min_synthetic_ramp() -> None:
    points = [(0.0, 50.0), (60.0, 51.0), (120.0, 52.0), (180.0, 53.0)]
    assert linear_slope_per_min(points) == pytest.approx(1.0)


def test_pre_onset_mean_uses_available_window() -> None:
    samples = [_sample(0.0, cpu=20.0), _sample(60.0, cpu=30.0)]
    mean, win_s = pre_onset_mean(samples, target_window_s=600.0)
    assert mean.cpu_pct == pytest.approx(25.0)
    assert win_s == pytest.approx(60.0)


def test_evaluate_disk_temp_sustained_vs_short_ramp() -> None:
    m = MINIMUMS_BY_FAULT[FaultType.DISK_TEMP_FILES]
    pre = [_sample(0.0, disk=53.0), _sample(60.0, disk=53.0)]

    # Sustained 0.6/min for 360s -> PASS
    good = [_sample(100.0 + i * 30.0, disk=53.0 + i * 0.3) for i in range(13)]
    res_good = evaluate_fault(m, pre, good)
    assert res_good.status == "PASS"

    # Short 120s ramp then flat -> FAIL
    short = [
        _sample(100.0, disk=53.0),
        _sample(160.0, disk=53.8),
        _sample(220.0, disk=54.6),
        _sample(280.0, disk=54.6),
        _sample(340.0, disk=54.6),
    ]
    res_short = evaluate_fault(m, pre, short)
    assert res_short.status == "FAIL"


def test_evaluate_service_down_either_direction() -> None:
    m = MINIMUMS_BY_FAULT[FaultType.SERVICE_DOWN]
    pre = [_sample(0.0, cpu=26.0), _sample(60.0, cpu=26.0)]

    down = [_sample(100.0 + i * 10.0, cpu=2.0) for i in range(8)]
    assert evaluate_fault(m, pre, down).status == "PASS"

    up = [_sample(100.0 + i * 10.0, cpu=42.0) for i in range(8)]
    assert evaluate_fault(m, pre, up).status == "PASS"

    too_brief = [_sample(100.0, cpu=2.0), _sample(120.0, cpu=2.0)]
    assert evaluate_fault(m, pre, too_brief).status == "FAIL"


def test_evaluate_config_error_either_or_and_cpu_visibility_note() -> None:
    m = MINIMUMS_BY_FAULT[FaultType.CONFIG_ERROR]
    pre = [_sample(0.0, cpu=26.0, cs=85_000.0), _sample(60.0, cpu=26.0, cs=85_000.0)]

    # CPU flat (+2), but cs drops 85k -> 3.6k (~23.6x >= 5x) -> PASS with visibility note
    cs_only = [_sample(100.0 + i * 10.0, cpu=28.0, cs=3_600.0) for i in range(5)]
    res = evaluate_fault(m, pre, cs_only)
    assert res.status == "PASS"
    assert res.cpu_visibility_note is not None
    assert "no" in res.cpu_visibility_note.lower()

    # Neither CPU +10 nor cs 5x -> FAIL
    neither = [_sample(100.0 + i * 10.0, cpu=28.0, cs=70_000.0) for i in range(5)]
    assert evaluate_fault(m, pre, neither).status == "FAIL"


# --- Runner tests ---


def test_runner_executes_in_order_with_resets_before_and_after(
    tmp_path: Path,
) -> None:
    # Provide enough samples that each fault runs briefly or reaches max_run_s quickly
    samples = [_sample(float(i * 100), disk=53.0 + i * 0.1) for i in range(200)]
    metrics = FakeMetricsSource(samples=samples)
    controller = FakeFaultController()
    reset_runner = FakeResetRunner()

    results = run_signature_check(
        minimums=SIGNATURE_MINIMUMS,
        metrics=metrics,
        controller=controller,
        reset_runner=reset_runner,
        disk_path=tmp_path,
        sample_interval_s=100.0,
    )

    assert [r.fault_type for r in results] == [m.fault_type for m in SIGNATURE_MINIMUMS]
    # 2 resets per fault (before and after) = 10
    assert reset_runner.calls == 10
    assert controller.active is None
    assert [e[0] for e in controller.events] == [
        "start",
        "stop",
        "start",
        "stop",
        "start",
        "stop",
        "start",
        "stop",
        "start",
        "stop",
    ]


def test_runner_undoes_even_when_sampling_raises(tmp_path: Path) -> None:
    samples = [_sample(0.0), _sample(10.0)]
    metrics = FakeMetricsSource(samples=samples, raise_on_call=3)
    controller = FakeFaultController()
    reset_runner = FakeResetRunner()

    with pytest.raises(RuntimeError, match="metrics failure"):
        run_signature_check(
            minimums=(MINIMUMS_BY_FAULT[FaultType.DISK_LOGS],),
            metrics=metrics,
            controller=controller,
            reset_runner=reset_runner,
            disk_path=tmp_path,
            sample_interval_s=60.0,
        )

    assert controller.active is None
    assert ("stop", "disk_logs") in controller.events


def test_runner_safety_abort_on_disk_85_and_ram_60(tmp_path: Path) -> None:
    # 1 pre-onset sample (disk 53, ram 4), then fault sample hits disk 86%
    samples_disk = [
        _sample(0.0, disk=53.0),
        _sample(60.0, disk=53.0),
        _sample(120.0, disk=86.0),
    ]
    res_disk = run_signature_check(
        minimums=(MINIMUMS_BY_FAULT[FaultType.DISK_TEMP_FILES],),
        metrics=FakeMetricsSource(samples_disk),
        controller=FakeFaultController(),
        reset_runner=FakeResetRunner(),
        disk_path=tmp_path,
        sample_interval_s=60.0,
    )
    assert res_disk[0].status == "ABORTED"
    assert "safety limit" in res_disk[0].reason.lower()

    # RAM > 60%
    samples_ram = [
        _sample(0.0, ram=4.0),
        _sample(60.0, ram=4.0),
        _sample(120.0, ram=61.0),
    ]
    res_ram = run_signature_check(
        minimums=(MINIMUMS_BY_FAULT[FaultType.MEMORY_LEAK],),
        metrics=FakeMetricsSource(samples_ram),
        controller=FakeFaultController(),
        reset_runner=FakeResetRunner(),
        disk_path=tmp_path,
        sample_interval_s=60.0,
    )
    assert res_ram[0].status == "ABORTED"


def test_runner_signal_interrupt_undoes_and_resets(tmp_path: Path) -> None:
    samples = [_sample(0.0), _sample(60.0)]
    metrics = FakeMetricsSource(
        samples=samples, raise_on_call=3, raise_exc=KeyboardInterrupt()
    )
    controller = FakeFaultController()
    reset_runner = FakeResetRunner()

    with pytest.raises(KeyboardInterrupt):
        run_signature_check(
            minimums=(MINIMUMS_BY_FAULT[FaultType.DISK_LOGS],),
            metrics=metrics,
            controller=controller,
            reset_runner=reset_runner,
            disk_path=tmp_path,
            sample_interval_s=60.0,
        )

    assert controller.active is None
    assert reset_runner.calls == 2


def test_runner_refuses_when_baseline_not_in_band(tmp_path: Path) -> None:
    controller = FakeFaultController()
    with pytest.raises(BaselineNotCleanError):
        run_signature_check(
            minimums=(MINIMUMS_BY_FAULT[FaultType.DISK_LOGS],),
            metrics=FakeMetricsSource([_sample(0.0)]),
            controller=controller,
            reset_runner=FakeResetRunner([_baseline_bad()]),
            disk_path=tmp_path,
            sample_interval_s=60.0,
        )
    assert controller.events == []


# --- Report / CSV tests ---


def test_report_csv_writes_under_evaluation_and_refuses_outside(
    tmp_path: Path,
) -> None:
    eval_dir = tmp_path / "evaluation"
    eval_dir.mkdir()
    res = evaluate_fault(
        MINIMUMS_BY_FAULT[FaultType.MEMORY_LEAK],
        [_sample(0.0, ram=4.0)],
        [_sample(60.0, ram=16.0)],
    )
    table = format_report_table([res])
    assert "memory_leak" in table
    assert "PASS" in table

    out_path = write_report_csv(
        [res], eval_dir / "signature_check.csv", repo_root=tmp_path
    )
    text = out_path.read_text(encoding="utf-8")
    assert "VM output, pasted by developer" in text
    assert (
        "fault_type,status,measured,threshold,pre_window_s,fault_window_s,reason"
        in text
    )

    with pytest.raises(ValueError, match="evaluation"):
        write_report_csv([res], tmp_path / "outside.csv", repo_root=tmp_path)

    with pytest.raises(ValueError, match="signature_check.csv"):
        write_report_csv([res], eval_dir / "other.csv", repo_root=tmp_path)


# --- CLI tests ---


def test_cli_dry_run_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(root))
    monkeypatch.setattr(
        "testbed.signature.__main__.guard_from_settings",
        lambda _s=None: SandboxGuard(root, is_mount=lambda _p: True),
    )

    def fail_build(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Adapters must not be built during --dry-run")

    monkeypatch.setattr("testbed.signature.__main__._build_adapters", fail_build)

    rc = main(["--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "disk_temp_files" in out
    assert "config_error" in out


def test_cli_mount_guard_refuses_and_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(root))

    def fail_build(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Adapters must not be built when mount guard refuses")

    monkeypatch.setattr("testbed.signature.__main__._build_adapters", fail_build)

    with pytest.raises(SandboxNotMounted):
        main([])


def test_cli_proves_guard_is_what_stops_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(root))
    monkeypatch.setattr(
        "testbed.signature.__main__.guard_from_settings",
        lambda _s=None: SandboxGuard(root, is_mount=lambda _p: True),
    )

    reached = False

    def spy_build(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal reached
        reached = True
        raise RuntimeError("adapter construction reached")

    monkeypatch.setattr("testbed.signature.__main__._build_adapters", spy_build)

    with pytest.raises(RuntimeError, match="adapter construction reached"):
        main([])
    assert reached is True


def test_cli_only_unknown_fault_exits_nonzero() -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--only", "not_a_fault"])
    assert exc_info.value.code != 0
