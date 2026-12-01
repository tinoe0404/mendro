"""Tests for reset planning, safe sandboxed deletion, adapters, and CLI."""

from __future__ import annotations

import os
import subprocess
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from testbed.sandbox import SandboxGuard, SandboxNotMounted, SandboxViolation
from testbed.scripts.adapters import SystemdServiceControl
from testbed.scripts.baseline import BaselineBand
from testbed.scripts.ports import ALLOWED_UNITS
from testbed.scripts.reset import (
    DirectoryListing,
    ResetPlan,
    execute_reset,
    main,
    plan_reset,
    scan_cleanup_dirs,
)
from testbed.settings import TestbedSettings


class FakeServiceControl:
    """Fake service control recording calls in order."""

    def __init__(self, fail_stop_unit: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self._fail_stop_unit = fail_stop_unit
        self._active: dict[str, bool] = {u: True for u in ALLOWED_UNITS}

    def start(self, unit: str) -> None:
        if unit not in ALLOWED_UNITS:
            raise ValueError(f"Disallowed unit: {unit}")
        self.calls.append(("start", unit))
        self._active[unit] = True

    def stop(self, unit: str) -> None:
        if unit not in ALLOWED_UNITS:
            raise ValueError(f"Disallowed unit: {unit}")
        self.calls.append(("stop", unit))
        if self._fail_stop_unit == unit:
            raise RuntimeError(f"Failed to stop {unit}")
        self._active[unit] = False

    def is_active(self, unit: str) -> bool:
        if unit not in ALLOWED_UNITS:
            raise ValueError(f"Disallowed unit: {unit}")
        return self._active.get(unit, False)


class FakeSleeper:
    """Fake sleeper recording sleeps."""

    def __init__(self) -> None:
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


class FakeMetrics:
    """Fake metrics returning fixed values."""

    def __init__(
        self, cpu: float = 26.0, ram: float = 20.0, disk: float = 50.0
    ) -> None:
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


def _make_sandbox(tmp_path: Path) -> tuple[TestbedSettings, SandboxGuard]:
    root = tmp_path / "sandbox"
    labels = tmp_path / "labels"
    for sub in ("app/tmp", "app/logs", "app/config", "ballast"):
        (root / sub).mkdir(parents=True)
    labels.mkdir(parents=True)
    (root / "app" / "config" / "settings.yaml.good").write_text(
        "reload_interval_s: 5.0\n", encoding="utf-8"
    )
    (root / "app" / "config" / "settings.yaml").write_text(
        "reload_interval_s: 0.0\n", encoding="utf-8"
    )
    (root / "ballast" / "ballast.bin").write_bytes(b"0" * 64)
    (labels / "run1.json").write_text("{}", encoding="utf-8")
    settings = TestbedSettings(sandbox_root=root, labels_dir=labels)
    guard = SandboxGuard(root, is_mount=lambda _p: True)
    return settings, guard


def test_plan_reset_is_frozen_and_ordered(tmp_path: Path) -> None:
    """plan_reset returns a frozen ResetPlan with the exact ordered steps."""
    settings, _ = _make_sandbox(tmp_path)
    listing = DirectoryListing(
        tmp_entries=(settings.tmp_dir / "a.csv",),
        logs_entries=(settings.logs_dir / "app.log",),
    )
    plan = plan_reset(settings, listing)

    assert isinstance(plan, ResetPlan)
    with pytest.raises(FrozenInstanceError):
        plan.wait_s = 0.0  # type: ignore[misc]

    step_kinds = [(s.kind, s.target) for s in plan.steps]
    assert step_kinds == [
        ("stop_service", "shopload.service"),
        ("stop_service", "shopapp.service"),
        ("empty_dir", str(settings.tmp_dir)),
        ("empty_dir", str(settings.logs_dir)),
        ("restore_config", str(settings.config_file)),
        ("start_service", "postgresql.service"),
        ("start_service", "shopapp.service"),
        ("start_service", "shopload.service"),
        ("wait", "5.0s"),
        ("verify_baseline", str(settings.sandbox_root)),
    ]


def test_execute_reset_clears_tmp_and_logs_and_preserves_protected(
    tmp_path: Path,
) -> None:
    """Removes tmp/logs contents, keeps dirs, restores config, preserves ballast/labels."""
    settings, guard = _make_sandbox(tmp_path)
    (settings.tmp_dir / "export1.csv").write_text("a,b\n", encoding="utf-8")
    nested = settings.tmp_dir / "nested" / "sub"
    nested.mkdir(parents=True)
    (nested / "deep.csv").write_text("1,2\n", encoding="utf-8")
    (settings.logs_dir / "shopapp.log").write_text("log\n", encoding="utf-8")

    listing = scan_cleanup_dirs(settings)
    plan = plan_reset(settings, listing)
    services = FakeServiceControl()
    sleeper = FakeSleeper()
    metrics = FakeMetrics()

    result = execute_reset(
        plan=plan,
        settings=settings,
        guard=guard,
        services=services,
        metrics=metrics,
        sleeper=sleeper,
        band=BaselineBand(),
    )

    assert result.in_band is True
    assert settings.tmp_dir.is_dir()
    assert settings.logs_dir.is_dir()
    assert list(settings.tmp_dir.iterdir()) == []
    assert list(settings.logs_dir.iterdir()) == []
    assert (
        settings.config_file.read_text(encoding="utf-8") == "reload_interval_s: 5.0\n"
    )
    assert (settings.ballast_dir / "ballast.bin").exists()
    assert (settings.labels_dir / "run1.json").exists()
    assert services.calls == [
        ("stop", "shopload.service"),
        ("stop", "shopapp.service"),
        ("start", "postgresql.service"),
        ("start", "shopapp.service"),
        ("start", "shopload.service"),
    ]


def test_execute_reset_unlinks_symlink_without_touching_outside_target(
    tmp_path: Path,
) -> None:
    """Symlink inside tmp pointing outside sandbox is unlinked; target is untouched."""
    settings, guard = _make_sandbox(tmp_path)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "secret.txt"
    outside_file.write_text("do-not-delete", encoding="utf-8")

    symlink_file = settings.tmp_dir / "evil_file_link"
    os.symlink(outside_file, symlink_file)
    symlink_dir = settings.tmp_dir / "evil_dir_link"
    os.symlink(outside_dir, symlink_dir)

    listing = scan_cleanup_dirs(settings)
    plan = plan_reset(settings, listing)
    execute_reset(
        plan=plan,
        settings=settings,
        guard=guard,
        services=FakeServiceControl(),
        metrics=FakeMetrics(),
        sleeper=FakeSleeper(),
        band=BaselineBand(),
    )

    assert not symlink_file.exists() and not symlink_file.is_symlink()
    assert not symlink_dir.exists() and not symlink_dir.is_symlink()
    assert outside_file.exists()
    assert outside_file.read_text(encoding="utf-8") == "do-not-delete"


def test_execute_reset_aborts_before_deletion_if_stop_fails(tmp_path: Path) -> None:
    """Failing stop step aborts before any file deletion."""
    settings, guard = _make_sandbox(tmp_path)
    tmp_file = settings.tmp_dir / "keep.csv"
    tmp_file.write_text("data", encoding="utf-8")

    plan = plan_reset(settings, scan_cleanup_dirs(settings))
    services = FakeServiceControl(fail_stop_unit="shopapp.service")

    with pytest.raises(RuntimeError, match="Failed to stop shopapp.service"):
        execute_reset(
            plan=plan,
            settings=settings,
            guard=guard,
            services=services,
            metrics=FakeMetrics(),
            sleeper=FakeSleeper(),
            band=BaselineBand(),
        )

    assert tmp_file.exists()


def test_execute_reset_refuses_outside_sandbox_path_and_deletes_nothing(
    tmp_path: Path,
) -> None:
    """Path resolving outside sandbox raises SandboxViolation and deletes nothing."""
    settings, guard = _make_sandbox(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("important", encoding="utf-8")
    inside = settings.tmp_dir / "inside.txt"
    inside.write_text("temp", encoding="utf-8")

    bad_plan = plan_reset(
        settings,
        DirectoryListing(tmp_entries=(inside, outside), logs_entries=()),
    )

    with pytest.raises(SandboxViolation):
        execute_reset(
            plan=bad_plan,
            settings=settings,
            guard=guard,
            services=FakeServiceControl(),
            metrics=FakeMetrics(),
            sleeper=FakeSleeper(),
            band=BaselineBand(),
        )

    assert outside.exists()
    assert inside.exists()


def test_execute_reset_refuses_missing_good_config_before_deletion(
    tmp_path: Path,
) -> None:
    """Missing settings.yaml.good refuses before stopping services or deleting files."""
    settings, guard = _make_sandbox(tmp_path)
    (settings.config_dir / "settings.yaml.good").unlink()
    tmp_file = settings.tmp_dir / "keep.csv"
    tmp_file.write_text("data", encoding="utf-8")

    plan = plan_reset(settings, scan_cleanup_dirs(settings))
    services = FakeServiceControl()

    with pytest.raises(FileNotFoundError, match="settings.yaml.good"):
        execute_reset(
            plan=plan,
            settings=settings,
            guard=guard,
            services=services,
            metrics=FakeMetrics(),
            sleeper=FakeSleeper(),
            band=BaselineBand(),
        )

    assert tmp_file.exists()
    assert services.calls == []


@given(
    names=st.lists(
        st.text(
            alphabet=st.characters(
                whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters="_-."
            ),
            min_size=1,
            max_size=12,
        ).filter(lambda s: s not in {".", ".."}),
        min_size=1,
        max_size=6,
    )
)
def test_hypothesis_deleted_paths_stay_within_tmp_and_logs(
    tmp_path_factory: pytest.TempPathFactory, names: list[str]
) -> None:
    """For arbitrary file names, deletions stay strictly within tmp_dir and logs_dir."""
    base = tmp_path_factory.mktemp("hyp_reset")
    settings, guard = _make_sandbox(base)
    outside = base / "outside_sentinel.txt"
    outside.write_text("safe", encoding="utf-8")

    for name in names:
        (settings.tmp_dir / name).write_text("x", encoding="utf-8")
        (settings.logs_dir / name).write_text("y", encoding="utf-8")

    plan = plan_reset(settings, scan_cleanup_dirs(settings))
    for target in (*plan.tmp_targets, *plan.logs_targets):
        resolved = guard.resolve(target)
        assert resolved.is_relative_to(
            settings.tmp_dir.resolve()
        ) or resolved.is_relative_to(settings.logs_dir.resolve())

    execute_reset(
        plan=plan,
        settings=settings,
        guard=guard,
        services=FakeServiceControl(),
        metrics=FakeMetrics(),
        sleeper=FakeSleeper(),
        band=BaselineBand(),
    )

    assert outside.exists()
    assert list(settings.tmp_dir.iterdir()) == []
    assert list(settings.logs_dir.iterdir()) == []


def test_systemd_adapter_rejects_disallowed_unit_and_uses_arg_list() -> None:
    """ServiceControl rejects unknown units and passes argument lists without shell."""
    recorded: list[tuple[list[str], dict[str, Any]]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        recorded.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout="active\n", stderr="")

    ctrl = SystemdServiceControl(runner=fake_run)
    with pytest.raises(ValueError, match="Disallowed unit"):
        ctrl.start("nginx.service")

    ctrl.stop("shopload.service")
    ctrl.start("shopapp.service")
    assert ctrl.is_active("postgresql.service") is True

    assert recorded[0][0] == [
        "sudo",
        "-n",
        "/usr/bin/systemctl",
        "stop",
        "shopload.service",
    ]
    assert recorded[1][0] == [
        "sudo",
        "-n",
        "/usr/bin/systemctl",
        "start",
        "shopapp.service",
    ]
    assert recorded[2][0] == [
        "sudo",
        "-n",
        "/usr/bin/systemctl",
        "is-active",
        "postgresql.service",
    ]
    for cmd, kwargs in recorded:
        assert isinstance(cmd, list)
        assert kwargs.get("shell", False) is False


def test_cli_dry_run_prints_plan_and_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    """--dry-run prints the plan and never constructs real adapters."""
    settings, _ = _make_sandbox(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(settings.labels_dir))

    def fail_build_adapters() -> None:
        raise AssertionError("Adapters must not be built during --dry-run")

    monkeypatch.setattr("testbed.scripts.reset._build_adapters", fail_build_adapters)
    monkeypatch.setattr(
        "testbed.scripts.reset.guard_from_settings",
        lambda s=None: SandboxGuard(settings.sandbox_root, is_mount=lambda _p: True),
    )

    rc = main(["--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "shopload.service" in out
    assert "verify_baseline" in out


def test_cli_mount_guard_refuses_and_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mount guard refuses with TESTBED_SANDBOX_ROOT=tmp_path and builds no adapter."""
    root = tmp_path / "sandbox"
    root.mkdir()
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(root))

    def fail_build_adapters() -> None:
        raise AssertionError("Adapters must not be built when mount guard refuses")

    monkeypatch.setattr("testbed.scripts.reset._build_adapters", fail_build_adapters)

    with pytest.raises(SandboxNotMounted):
        main([])


def test_cli_proceeds_when_mount_guard_passes_and_fails_on_out_of_band(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Proves mount guard was the blocker and out-of-band baseline returns non-zero."""
    settings, _ = _make_sandbox(tmp_path)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(settings.sandbox_root))
    monkeypatch.setenv("TESTBED_LABELS_DIR", str(settings.labels_dir))
    monkeypatch.setattr(
        "testbed.scripts.reset.guard_from_settings",
        lambda s=None: SandboxGuard(settings.sandbox_root, is_mount=lambda _p: True),
    )
    monkeypatch.setattr(
        "testbed.scripts.reset._build_adapters",
        lambda: (
            FakeServiceControl(),
            FakeMetrics(cpu=90.0),
            FakeSleeper(),
        ),
    )

    rc = main([])
    assert rc == 1
