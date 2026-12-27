"""Task A tests (tests first) for V4 LinuxEvidenceSource hardening."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

import pytest

from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.evidence.linux import LinuxEvidenceSource, _count_proc_net_tcp
from mendro.models.core import ActionSpec, FixPlan, Policy, Sample
from mendro.models.enums import CheckStatus, FaultType, Operation, PlanSource, Risk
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


def test_linux_evidence_source_defaults(tmp_path: Path) -> None:
    source = _source(tmp_path)
    assert source._dir_walk_deadline_s == 2.0
    assert source._busy_connection_threshold is None
    assert source._space_margin_bytes == VerifierSettings().space_margin_bytes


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

    s_unwritable = _source(
        tmp_path,
        quarantine_dir=quarantine,
        archive_dir=archive,
        free_bytes_provider=lambda _p: 10_000,
        writable_checker=lambda p: Path(p) != quarantine,
        space_margin_bytes=100,
    )
    assert s_unwritable.path_info(str(target))["quarantine_writable"] is False

    s_low_space = _source(
        tmp_path,
        quarantine_dir=quarantine,
        archive_dir=archive,
        free_bytes_provider=lambda _p: 550,
        writable_checker=lambda _p: True,
        space_margin_bytes=100,
    )
    info_low = s_low_space.path_info(str(target))
    assert info_low["quarantine_writable"] is False
    assert info_low["archive_space_free"] is False


def test_path_info_omits_precondition_key_on_oserror(tmp_path: Path) -> None:
    target = tmp_path / "tmp_dir"
    target.mkdir()
    (target / "a.bin").write_bytes(b"x" * 100)
    quarantine = tmp_path / "quarantine"
    archive = tmp_path / "archive"
    quarantine.mkdir()
    archive.mkdir()

    def boom(_path: Path) -> int:
        raise OSError("statvfs failed")

    source = _source(
        tmp_path,
        quarantine_dir=quarantine,
        archive_dir=archive,
        free_bytes_provider=boom,
        writable_checker=lambda _p: True,
    )
    info = source.path_info(str(target))
    assert "quarantine_writable" not in info
    assert "archive_space_free" not in info


def test_service_state_shopapp_default_threshold_none_returns_connections_and_omits_busy(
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
    source = _source(
        tmp_path,
        command_runner=runner.run,
        tcp_port_connections=lambda port: 7 if port == 8000 else 0,
    )
    info = source.service_state("shopapp.service")
    assert info["connections"] == 7
    assert "busy" not in info
    assert len(runner.calls) == 1


def test_service_state_shopapp_with_threshold_sets_busy_and_connections(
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
    assert info_idle["connections"] == 4
    assert info_idle["busy"] is False

    source_busy = _source(
        tmp_path,
        command_runner=runner.run,
        tcp_port_connections=lambda port: 25 if port == 8000 else 0,
        busy_connection_threshold=20,
    )
    info_busy = source_busy.service_state("shopapp.service")
    assert info_busy["connections"] == 25
    assert info_busy["busy"] is True


def test_service_state_omits_busy_and_connections_on_shopapp_probe_error(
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

    def boom(_port: int) -> int:
        raise OSError("proc unreadable")

    source = _source(
        tmp_path,
        command_runner=runner.run,
        tcp_port_connections=boom,
        busy_connection_threshold=20,
    )
    info = source.service_state("shopapp.service")
    assert "busy" not in info
    assert "connections" not in info


def test_count_proc_net_tcp_parses_ipv4_ipv6_ports_states_and_malformed_lines(
    tmp_path: Path,
) -> None:
    tcp4 = tmp_path / "tcp"
    tcp6 = tmp_path / "tcp6"
    # 0x1F40 == 8000, 0x1F41 == 8001; state 01 == ESTABLISHED, 0A == LISTEN, 06 == TIME_WAIT
    tcp4.write_text(
        "\n".join(
            [
                "  sl  local_address rem_address   st tx_queue rx_queue",
                "   0: 0100007F:1F40 0100007F:C350 01 00000000:00000000",
                "   1: 0100007F:1F40 00000000:0000 0A 00000000:00000000",
                "   2: 0100007F:1F40 0100007F:C351 06 00000000:00000000",
                "   3: 0100007F:1F41 0100007F:C352 01 00000000:00000000",
                "",
                "malformed_short_line",
                "   4: bad_addr_no_colon 01",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    tcp6_hdr = "  sl  local_address  remote_address  st"
    tcp6_row0 = (
        "   0: 00000000000000000000000000000001:1F40 00000000000000000000000000000001:D000 01"
    )
    tcp6_row1 = (
        "   1: 00000000000000000000000000000001:1F40 00000000000000000000000000000000:0000 0A"
    )
    tcp6.write_text(
        "\n".join([tcp6_hdr, tcp6_row0, tcp6_row1]) + "\n",
        encoding="utf-8",
    )

    assert _count_proc_net_tcp(8000, proc_paths=(tcp4, tcp6)) == 2


def test_count_proc_net_tcp_raises_oserror_when_neither_file_readable(tmp_path: Path) -> None:
    missing4 = tmp_path / "missing_tcp"
    missing6 = tmp_path / "missing_tcp6"
    with pytest.raises(OSError):
        _count_proc_net_tcp(8000, proc_paths=(missing4, missing6))


@pytest.mark.parametrize(
    ("active_state", "expect_false"),
    [
        ("inactive", True),
        ("failed", True),
        ("active", False),
        ("activating", False),
        ("reloading", False),
        ("deactivating", False),
        ("unknown", False),
    ],
)
def test_service_state_postgresql_busy_only_for_inactive_or_failed(
    tmp_path: Path, active_state: str, expect_false: bool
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
                f"ActiveState={active_state}\nSubState=dead\nMainPID=0\nLoadState=loaded\n",
                "",
            )
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    info = source.service_state("postgresql.service")
    if expect_false:
        assert info["busy"] is False
    else:
        assert "busy" not in info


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


def test_backup_info_reads_bare_64_char_sha256_file_from_testbed(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "settings.yaml"
    bak = cfg_dir / "settings.yaml.bak"
    sha = cfg_dir / "settings.yaml.bak.sha256"
    cfg.write_text("report_interval_s: 0.0\n", encoding="utf-8")
    bak_bytes = b"reload_interval_s: 5.0\nreport_interval_s: 60.0\n"
    bak.write_bytes(bak_bytes)
    # Exact format written by testbed/faults/adapters.py: bare 64-char hex digest + newline
    digest = hashlib.sha256(bak_bytes).hexdigest()
    sha.write_text(f"{digest}\n", encoding="utf-8")

    source = _source(tmp_path)
    info = source.backup_info(str(cfg))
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
