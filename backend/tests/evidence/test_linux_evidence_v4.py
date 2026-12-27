"""Task A tests (tests first) for V4 LinuxEvidenceSource hardening."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

import pytest

from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.models.core import FixPlan, Policy, Sample
from mendro.models.enums import CheckStatus, FaultType, Operation, PlanSource
from mendro.verifier.checks import check_target_allowed


def _sample() -> Sample:
    return Sample(
        timestamp=100.0,
        cpu_pct=10.0,
        ram_pct=20.0,
        disk_pct=30.0,
        disk_growth_pct_per_min=0.1,
        net_kbps=1.0,
        during_incident=False,
        llm_running=False,
    )


class FakeRunner:
    def __init__(
        self, responses: dict[tuple[str, ...], tuple[int, str, str]] | None = None
    ) -> None:
        self.responses = responses or {}
        self.calls: list[list[str]] = []

    def run(self, argv: list[str], *, timeout_s: float) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(argv))
        key = tuple(argv)
        if key not in self.responses:
            raise AssertionError(f"unexpected command: {argv}")
        code, out, err = self.responses[key]
        return subprocess.CompletedProcess(argv, code, stdout=out, stderr=err)


def _source(tmp_path: Path, **kwargs: Any) -> LinuxEvidenceSource:
    defaults: dict[str, Any] = {
        "metrics_provider": _sample,
        "command_runner": FakeRunner().run,
        "process_snapshot": lambda pid: None,
        "cgroup_pids_reader": lambda cg: [],
        "total_ram_bytes": 1024,
        "scope_roots": [str(tmp_path)],
    }
    defaults.update(kwargs)
    return LinuxEvidenceSource(**defaults)


def test_path_info_reports_quarantine_and_archive_preconditions_true(tmp_path: Path) -> None:
    target = tmp_path / "tmp_dir"
    target.mkdir()
    (target / "a.bin").write_bytes(b"x" * 100)
    quarantine = tmp_path.parent / f"{tmp_path.name}_quarantine"
    archive = tmp_path.parent / f"{tmp_path.name}_archive"
    quarantine.mkdir(exist_ok=True)
    archive.mkdir(exist_ok=True)

    source = _source(
        tmp_path,
        quarantine_dir=quarantine,
        archive_dir=archive,
        free_bytes_provider=lambda _p: 10_000,
        writable_checker=lambda _p: True,
        space_margin_bytes=1024,
    )
    info = source.path_info(str(target))
    assert info["quarantine_writable"] is True
    assert info["archive_space_free"] is True


def test_path_info_reports_quarantine_writable_false_when_not_writable_or_low_space(
    tmp_path: Path,
) -> None:
    target = tmp_path / "tmp_dir"
    target.mkdir()
    (target / "a.bin").write_bytes(b"x" * 500)
    quarantine = tmp_path / "quarantine"
    archive = tmp_path / "archive"
    quarantine.mkdir()
    archive.mkdir()

    # Not writable -> quarantine_writable=False
    s_unwritable = _source(
        tmp_path,
        quarantine_dir=quarantine,
        archive_dir=archive,
        free_bytes_provider=lambda _p: 10_000,
        writable_checker=lambda p: Path(p) != quarantine,
        space_margin_bytes=100,
    )
    assert s_unwritable.path_info(str(target))["quarantine_writable"] is False

    # Insufficient free space for target + margin -> both False
    s_low_space = _source(
        tmp_path,
        quarantine_dir=quarantine,
        archive_dir=archive,
        free_bytes_provider=lambda _p: 550,  # < 500 + 100
        writable_checker=lambda _p: True,
        space_margin_bytes=100,
    )
    info_low = s_low_space.path_info(str(target))
    assert info_low["quarantine_writable"] is False
    assert info_low["archive_space_free"] is False


def test_service_state_uses_single_systemctl_show_and_shopapp_busy_port_8000(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "shopapp.service",
            ): (
                0,
                "ActiveState=active\nSubState=running\nMainPID=123\nLoadState=loaded\n",
                "",
            )
        }
    )
    source_idle = _source(
        tmp_path,
        command_runner=runner.run,
        tcp_port_connections=lambda port: 4 if port == 8000 else 0,
        busy_connection_threshold=20,
    )
    info_idle = source_idle.service_state("shopapp.service")
    assert info_idle["busy"] is False
    assert len(runner.calls) == 1

    source_busy = _source(
        tmp_path,
        command_runner=runner.run,
        tcp_port_connections=lambda port: 25 if port == 8000 else 0,
        busy_connection_threshold=20,
    )
    assert source_busy.service_state("shopapp.service")["busy"] is True


def test_service_state_omits_busy_on_shopapp_probe_error(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "shopapp.service",
            ): (
                0,
                "ActiveState=active\nSubState=running\nMainPID=123\nLoadState=loaded\n",
                "",
            )
        }
    )

    def boom(_port: int) -> int:
        raise OSError("netstat denied")

    source = _source(tmp_path, command_runner=runner.run, tcp_port_connections=boom)
    info = source.service_state("shopapp.service")
    assert "busy" not in info


def test_service_state_postgresql_busy_false_when_inactive_and_omitted_when_active(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "postgresql.service",
            ): (
                0,
                "ActiveState=inactive\nSubState=dead\nMainPID=0\nLoadState=loaded\n",
                "",
            )
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    assert source.service_state("postgresql.service")["busy"] is False

    runner_active = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "postgresql.service",
            ): (
                0,
                "ActiveState=active\nSubState=running\nMainPID=456\nLoadState=loaded\n",
                "",
            )
        }
    )
    source_active = _source(tmp_path, command_runner=runner_active.run)
    assert "busy" not in source_active.service_state("postgresql.service")


def test_dir_walk_deadline_raises_evidence_timeout(tmp_path: Path) -> None:
    d = tmp_path / "logs"
    d.mkdir()
    (d / "a.log").write_text("hi", encoding="utf-8")
    ticks = iter([0.0, 10.0])
    source = _source(tmp_path, dir_walk_deadline_s=1.0, monotonic=lambda: next(ticks))
    with pytest.raises(EvidenceTimeout):
        source.path_info(str(d))


def test_backup_info_supports_r05_config_directory_target(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "settings.yaml"
    bak = cfg_dir / "settings.yaml.bak"
    sha = cfg_dir / "settings.yaml.bak.sha256"
    cfg.write_text("report_interval_s: 0.0\n", encoding="utf-8")
    bak.write_bytes(b"report_interval_s: 60.0\n")
    digest = hashlib.sha256(b"report_interval_s: 60.0\n").hexdigest()
    sha.write_text(f"{digest}  settings.yaml.bak\n", encoding="utf-8")

    source = _source(tmp_path)
    info = source.backup_info(str(cfg_dir))
    assert info["exists"] is True
    assert info["checksum_matches"] is True


def test_unit_name_regex_aligned_between_linux_and_checks(tmp_path: Path) -> None:
    source = _source(tmp_path)
    with pytest.raises(EvidenceError):
        source.service_state("ShopApp.service")
    with pytest.raises(EvidenceError):
        source.service_state("-bad.service")

    policy = Policy(
        version=1,
        sandbox_root="/sandbox",
        protected_targets=[],
        actions={},
        thresholds={},
    )
    from mendro.models.core import ActionSpec
    from mendro.models.enums import Risk

    policy = Policy(
        version=1,
        sandbox_root="/sandbox",
        protected_targets=[],
        actions={
            Operation.RESTART_APPLICATION: ActionSpec(
                operation=Operation.RESTART_APPLICATION,
                allowed_faults=[FaultType.MEMORY_LEAK],
                base_risk=Risk.MEDIUM,
                scope_roots=["shopapp.service"],
                recovery_step="restart_previous_state",
                recovery_precondition="unit_known",
            )
        },
        thresholds={},
    )
    plan = FixPlan(
        operation=Operation.RESTART_APPLICATION,
        target="-bad.service",
        parameters={},
        fault_type=FaultType.MEMORY_LEAK,
        source=PlanSource.RULE,
        attempt=1,
    )
    res = check_target_allowed(plan, source, policy)
    assert res.status is CheckStatus.UNKNOWN
