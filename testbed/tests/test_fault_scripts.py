"""Tests for V1-6b fault scripts, adapters, orchestration, and CLI."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from testbed.faults.__main__ import main
from testbed.faults.adapters import SandboxConfigPort
from testbed.faults.faults import (
    ConfigErrorFault,
    DiskLogsFault,
    DiskTempFilesFault,
    MemoryLeakFault,
    ServiceDownFault,
)
from testbed.faults.labels import FaultMode, FaultType, LabelStore
from testbed.faults.runner import (
    ActiveFaultError,
    BaselineNotCleanError,
    NoActiveFaultError,
    run_fault,
    start_fault,
    stop_active_fault,
)
from testbed.sandbox import SandboxGuard, SandboxNotMounted, SandboxViolation
from testbed.scripts.baseline import BaselineBand
from testbed.settings import TestbedSettings


class FakeClock:
    """Deterministic clock advancing on each read if configured."""

    def __init__(self, start: float = 1_700_000_000.0, step: float = 1.0) -> None:
        self._now = start
        self._step = step

    def time(self) -> float:
        val = self._now
        self._now += self._step
        return val


class FakeSleeper:
    """Fake sleeper that can optionally raise on sleep (simulating error or signal)."""

    def __init__(
        self,
        raise_exc: BaseException | None = None,
        raise_after_calls: int = 0,
    ) -> None:
        self.sleeps: list[float] = []
        self._raise_exc = raise_exc
        self._raise_after_calls = raise_after_calls

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if self._raise_exc is not None and len(self.sleeps) > self._raise_after_calls:
            raise self._raise_exc


class FakeMetrics:
    """Fake metrics returning fixed readings."""

    def __init__(self, cpu: float = 25.0, ram: float = 4.0, disk: float = 53.0) -> None:
        self._cpu = cpu
        self._ram = ram
        self._disk = disk

    def cpu_pct(self, window_s: float) -> float:
        _ = window_s
        return self._cpu

    def ram_pct(self) -> float:
        return self._ram

    def disk_pct(self, path: Path) -> float:
        _ = path
        return self._disk


class FakeAdminPort:
    """Fake admin port recording set_flag calls."""

    def __init__(self, fail_on_disable: bool = False) -> None:
        self.calls: list[tuple[str, bool]] = []
        self._fail_on_disable = fail_on_disable

    def set_flag(self, name: str, enabled: bool) -> None:
        self.calls.append((name, enabled))
        if self._fail_on_disable and not enabled:
            raise RuntimeError("admin HTTP down")


class FakeServiceControl:
    """Fake service control recording start/stop calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def start(self, unit: str) -> None:
        self.calls.append(("start", unit))

    def stop(self, unit: str) -> None:
        self.calls.append(("stop", unit))

    def is_active(self, unit: str) -> bool:
        _ = unit
        return True


class FakeConfigPort:
    """Fake config port recording operations."""

    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.data: dict[str, Any] = dict(
            initial
            or {
                "reload_interval_s": 5.0,
                "log_level": "INFO",
                "background_workers": 1,
                "report_interval_s": 60.0,
                "report_payload_kb": 1,
            }
        )
        self.backup: dict[str, Any] | None = None
        self.calls: list[str] = []

    def read_yaml(self) -> dict[str, Any]:
        self.calls.append("read_yaml")
        return dict(self.data)

    def write_yaml_atomic(self, data: dict[str, Any]) -> None:
        self.calls.append("write_yaml_atomic")
        self.data = dict(data)

    def save_backup(self) -> None:
        self.calls.append("save_backup")
        self.backup = dict(self.data)

    def restore_from_backup(self) -> None:
        self.calls.append("restore_from_backup")
        if self.backup is None:
            raise FileNotFoundError("No backup")
        self.data = dict(self.backup)


def _setup_env(
    tmp_path: Path,
) -> tuple[TestbedSettings, SandboxGuard, LabelStore, FakeClock]:
    root = tmp_path / "sandbox"
    labels = tmp_path / "labels"
    for sub in ("app/tmp", "app/logs", "app/config", "ballast"):
        (root / sub).mkdir(parents=True)
    labels.mkdir(parents=True)
    (root / "app" / "config" / "settings.yaml").write_text(
        "# healthy\nreload_interval_s: 5.0\nlog_level: INFO\n"
        "background_workers: 1\nreport_interval_s: 60.0\nreport_payload_kb: 1\n",
        encoding="utf-8",
    )
    settings = TestbedSettings(sandbox_root=root, labels_dir=labels)
    guard = SandboxGuard(root, is_mount=lambda _p: True)
    clock = FakeClock()
    store = LabelStore(labels_dir=labels, clock=clock)
    return settings, guard, store, clock


# --- Individual fault unit tests ---


def test_disk_temp_files_fault_apply_and_undo_idempotent(tmp_path: Path) -> None:
    settings, guard, _, _ = _setup_env(tmp_path)
    original_bytes = settings.config_file.read_bytes()
    admin = FakeAdminPort()
    config = SandboxConfigPort(settings=settings, guard=guard)
    fault = DiskTempFilesFault(admin=admin, config=config, export_rows=400)
    assert fault.fault_type == FaultType.DISK_TEMP_FILES
    assert fault.params == {"export_leak": 1, "export_rows": 400}

    fault.apply()
    assert admin.calls == [("export_leak", True)]
    assert config.read_yaml()["export_rows"] == 400

    fault.undo()
    fault.undo()
    assert admin.calls == [
        ("export_leak", True),
        ("export_leak", False),
        ("export_leak", False),
    ]
    assert settings.config_file.read_bytes() == original_bytes


def test_disk_logs_fault_apply_and_undo_idempotent() -> None:
    admin = FakeAdminPort()
    fault = DiskLogsFault(admin=admin)
    assert fault.fault_type == FaultType.DISK_LOGS
    fault.apply()
    fault.undo()
    fault.undo()
    assert admin.calls == [
        ("verbose_logging", True),
        ("verbose_logging", False),
        ("verbose_logging", False),
    ]


def test_memory_leak_fault_restores_exact_bytes_and_is_idempotent(
    tmp_path: Path,
) -> None:
    settings, guard, _, _ = _setup_env(tmp_path)
    original_bytes = settings.config_file.read_bytes()
    admin = FakeAdminPort()
    config = SandboxConfigPort(settings=settings, guard=guard)
    fault = MemoryLeakFault(admin=admin, config=config, cache_fill_kb_per_s=2048)
    assert fault.params == {"unbounded_cache": 1, "cache_fill_kb_per_s": 2048}

    fault.apply()
    assert admin.calls == [("unbounded_cache", True)]
    updated = config.read_yaml()
    assert updated["cache_fill_kb_per_s"] == 2048
    assert updated["report_payload_kb"] == 1

    fault.undo()
    fault.undo()
    assert settings.config_file.read_bytes() == original_bytes
    assert (settings.config_dir / "settings.yaml.bak").exists()


def test_config_error_fault_restores_exact_bytes_and_is_idempotent(
    tmp_path: Path,
) -> None:
    settings, guard, _, _ = _setup_env(tmp_path)
    original_bytes = settings.config_file.read_bytes()
    config = SandboxConfigPort(settings=settings, guard=guard)
    fault = ConfigErrorFault(config=config, background_workers=8, report_interval_s=0.0)

    fault.apply()
    updated = config.read_yaml()
    assert updated["background_workers"] == 8
    assert updated["report_interval_s"] == 0.0

    fault.undo()
    fault.undo()
    assert settings.config_file.read_bytes() == original_bytes
    assert (settings.config_dir / "settings.yaml.bak").exists()


def test_service_down_fault_order_and_undo_starts_postgres_even_if_admin_fails() -> (
    None
):
    admin = FakeAdminPort(fail_on_disable=True)
    services = FakeServiceControl()
    fault = ServiceDownFault(admin=admin, services=services)

    fault.apply()
    assert admin.calls == [("db_retry_loop", True)]
    assert services.calls == [("stop", "postgresql.service")]

    with pytest.raises(RuntimeError, match="admin HTTP down"):
        fault.undo()
    assert ("start", "postgresql.service") in services.calls


def test_sandbox_config_port_refuses_tampered_backup(tmp_path: Path) -> None:
    settings, guard, _, _ = _setup_env(tmp_path)
    config = SandboxConfigPort(settings=settings, guard=guard)
    config.save_backup()

    bak = settings.config_dir / "settings.yaml.bak"
    bak.write_text("tampered: true\n", encoding="utf-8")

    with pytest.raises(ValueError, match="checksum"):
        config.restore_from_backup()


def test_sandbox_config_port_refuses_path_outside_sandbox(tmp_path: Path) -> None:
    settings, guard, _, _ = _setup_env(tmp_path)
    outside = tmp_path / "outside_config"
    outside.mkdir()
    # Replace config_dir with a symlink pointing outside sandbox
    for child in settings.config_dir.iterdir():
        child.unlink()
    settings.config_dir.rmdir()
    os.symlink(outside, settings.config_dir)

    config = SandboxConfigPort(settings=settings, guard=guard)
    with pytest.raises(SandboxViolation):
        config.read_yaml()


# --- Orchestration tests ---


def test_start_and_stop_fault_lifecycle(tmp_path: Path) -> None:
    settings, guard, store, clock = _setup_env(tmp_path)
    admin = FakeAdminPort()
    fault = DiskLogsFault(admin=admin)

    label = start_fault(
        fault=fault,
        settings=settings,
        guard=guard,
        store=store,
        clock=clock,
        metrics=FakeMetrics(),
        sleeper=FakeSleeper(),
        band=BaselineBand(),
    )
    assert label.end_ts is None
    assert label.mode == FaultMode.ACCELERATED
    assert label.fault_type == FaultType.DISK_LOGS
    assert label.run_id.startswith("disk_logs-")

    completed = stop_active_fault(
        store=store,
        fault_factory=lambda _ft: fault,
    )
    assert completed.end_ts is not None
    assert completed.end_ts > completed.onset_ts


def test_stop_with_no_active_fault_raises(tmp_path: Path) -> None:
    _, _, store, _ = _setup_env(tmp_path)
    with pytest.raises(NoActiveFaultError, match="no active fault"):
        stop_active_fault(
            store=store,
            fault_factory=lambda _ft: DiskLogsFault(FakeAdminPort()),
        )


def test_second_start_while_active_refused_and_changes_nothing(
    tmp_path: Path,
) -> None:
    settings, guard, store, clock = _setup_env(tmp_path)
    admin = FakeAdminPort()
    fault = DiskLogsFault(admin=admin)

    start_fault(
        fault=fault,
        settings=settings,
        guard=guard,
        store=store,
        clock=clock,
        metrics=FakeMetrics(),
        sleeper=FakeSleeper(),
        band=BaselineBand(),
    )
    calls_before = list(admin.calls)

    with pytest.raises(ActiveFaultError):
        start_fault(
            fault=DiskTempFilesFault(admin=admin, config=FakeConfigPort()),
            settings=settings,
            guard=guard,
            store=store,
            clock=clock,
            metrics=FakeMetrics(),
            sleeper=FakeSleeper(),
            band=BaselineBand(),
        )
    assert admin.calls == calls_before


def test_apply_failure_triggers_undo_and_completes_label(tmp_path: Path) -> None:
    settings, guard, store, clock = _setup_env(tmp_path)

    class FailingApplyFault(DiskLogsFault):
        def apply(self) -> None:
            raise RuntimeError("boom on apply")

    admin = FakeAdminPort()
    fault = FailingApplyFault(admin=admin)

    with pytest.raises(RuntimeError, match="boom on apply"):
        start_fault(
            fault=fault,
            settings=settings,
            guard=guard,
            store=store,
            clock=clock,
            metrics=FakeMetrics(),
            sleeper=FakeSleeper(),
            band=BaselineBand(),
        )

    assert ("verbose_logging", False) in admin.calls
    runs = store.list_runs()
    assert len(runs) == 1
    assert store.load(runs[0]).end_ts is not None


def test_baseline_out_of_band_refuses_before_writing_label(tmp_path: Path) -> None:
    settings, guard, store, clock = _setup_env(tmp_path)
    admin = FakeAdminPort()
    fault = DiskLogsFault(admin=admin)

    with pytest.raises(BaselineNotCleanError):
        start_fault(
            fault=fault,
            settings=settings,
            guard=guard,
            store=store,
            clock=clock,
            metrics=FakeMetrics(cpu=90.0),
            sleeper=FakeSleeper(),
            band=BaselineBand(),
        )

    assert store.list_runs() == []
    assert admin.calls == []


@pytest.mark.parametrize("exc", [RuntimeError("boom"), KeyboardInterrupt()])
def test_run_fault_always_undoes_and_completes_in_finally(
    tmp_path: Path, exc: BaseException
) -> None:
    settings, guard, store, clock = _setup_env(tmp_path)
    admin = FakeAdminPort()
    fault = DiskLogsFault(admin=admin)

    with pytest.raises(type(exc)):
        run_fault(
            fault=fault,
            duration_s=10,
            settings=settings,
            guard=guard,
            store=store,
            clock=clock,
            metrics=FakeMetrics(),
            sleeper=FakeSleeper(raise_exc=exc, raise_after_calls=2),
            band=BaselineBand(),
        )

    assert admin.calls == [("verbose_logging", True), ("verbose_logging", False)]
    runs = store.list_runs()
    assert len(runs) == 1
    assert store.load(runs[0]).end_ts is not None


# --- CLI tests ---


def test_cli_dry_run_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    settings, _, _, _ = _setup_env(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(settings.labels_dir))
    monkeypatch.setattr(
        "testbed.faults.__main__.guard_from_settings",
        lambda _s=None: SandboxGuard(settings.sandbox_root, is_mount=lambda _p: True),
    )

    def fail_build(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Adapters must not be built during --dry-run")

    monkeypatch.setattr("testbed.faults.__main__._build_adapters", fail_build)

    rc = main(["disk_temp_files", "start", "--mode", "accelerated", "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "disk_temp_files" in out


def test_cli_mount_guard_refuses_and_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, _, _, _ = _setup_env(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(settings.labels_dir))

    def fail_build(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Adapters must not be built when mount guard refuses")

    monkeypatch.setattr("testbed.faults.__main__._build_adapters", fail_build)

    with pytest.raises(SandboxNotMounted):
        main(["disk_temp_files", "start", "--mode", "accelerated"])


def test_cli_proves_guard_is_what_stops_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, _, _, _ = _setup_env(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(settings.labels_dir))
    monkeypatch.setattr(
        "testbed.faults.__main__.guard_from_settings",
        lambda _s=None: SandboxGuard(settings.sandbox_root, is_mount=lambda _p: True),
    )

    reached = False

    def spy_build(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal reached
        reached = True
        raise RuntimeError("adapter construction reached")

    monkeypatch.setattr("testbed.faults.__main__._build_adapters", spy_build)

    with pytest.raises(RuntimeError, match="adapter construction reached"):
        main(["disk_temp_files", "start", "--mode", "accelerated"])
    assert reached is True


def test_cli_realistic_mode_exits_nonzero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, _, _, _ = _setup_env(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    rc = main(["disk_temp_files", "start", "--mode", "realistic"])
    assert rc != 0


@pytest.mark.parametrize("bad_duration", [0, -1, 3601])
def test_cli_duration_out_of_range_exits_nonzero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_duration: int
) -> None:
    settings, _, _, _ = _setup_env(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    rc = main(
        [
            "disk_temp_files",
            "run",
            "--mode",
            "accelerated",
            "--duration-s",
            str(bad_duration),
        ]
    )
    assert rc != 0


def test_cli_unknown_fault_exits_nonzero() -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["unknown_fault", "start", "--mode", "accelerated"])
    assert exc_info.value.code != 0


def test_cli_stop_with_no_active_fault_prints_message_and_exits_nonzero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    settings, _, store, clock = _setup_env(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(settings.labels_dir))
    monkeypatch.setattr(
        "testbed.faults.__main__.guard_from_settings",
        lambda _s=None: SandboxGuard(settings.sandbox_root, is_mount=lambda _p: True),
    )

    from testbed.faults.adapters import FaultAdapters

    monkeypatch.setattr(
        "testbed.faults.__main__._build_adapters",
        lambda _s, _g: FaultAdapters(
            admin=FakeAdminPort(),
            services=FakeServiceControl(),
            config=FakeConfigPort(),
            metrics=FakeMetrics(),
            clock=clock,
            sleeper=FakeSleeper(),
            store=store,
        ),
    )

    rc = main(["stop"])
    assert rc != 0
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "no active fault" in out.lower()
