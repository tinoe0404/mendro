from __future__ import annotations

import hashlib
import itertools
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.evidence.linux import LinuxEvidenceSource, _default_cgroup_pids_reader
from mendro.models.core import Sample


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


def test_metrics_returns_provider_sample(tmp_path: Path) -> None:
    source = _source(tmp_path)
    assert source.metrics() == _sample()


def test_metrics_wraps_provider_error(tmp_path: Path) -> None:
    def boom() -> Sample:
        raise RuntimeError("read failed")

    source = _source(tmp_path, metrics_provider=boom)
    with pytest.raises(EvidenceError):
        source.metrics()


def test_resolve_path_returns_normalised_canonical_path(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / "sub").mkdir()
    target = root / "real.txt"
    target.write_text("x", encoding="utf-8")
    link = root / "link.txt"
    link.symlink_to(target)
    source = _source(tmp_path, scope_roots=[str(root)])
    # includes .. segment that normalises away
    weird = str(root / "sub" / ".." / "link.txt")
    assert source.resolve_path(weird) == str(target.resolve())


def test_path_info_returns_file_metadata(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_bytes(b"hello")
    source = _source(tmp_path)
    info = source.path_info(str(target))
    assert info["exists"] is True
    assert info["is_file"] is True
    assert info["is_dir"] is False
    assert info["is_symlink"] is False
    assert info["size_bytes"] == 5
    assert "mode" in info


def test_path_info_reports_symlink_on_unresolved_path(tmp_path: Path) -> None:
    real = tmp_path / "real.txt"
    real.write_bytes(b"hello")
    link = tmp_path / "link.txt"
    link.symlink_to(real)
    source = _source(tmp_path)
    info = source.path_info(str(link))
    assert info["is_symlink"] is True
    assert info["exists"] is True
    assert info["path"] == str(real.resolve())


def test_path_info_rejects_symlink_whose_resolved_target_is_outside_scope(
    tmp_path: Path,
) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"secret")
    link = allowed / "link.txt"
    link.symlink_to(outside)
    source = _source(tmp_path, scope_roots=[str(allowed)])
    with pytest.raises(EvidenceError, match="outside scope"):
        source.path_info(str(link))

    # Relative symlink escape via ..
    rel = allowed / "rel.txt"
    rel.symlink_to(Path("..") / "outside.txt")
    with pytest.raises(EvidenceError, match="outside scope"):
        source.path_info(str(rel))

    # Symlink chain that escapes scope
    mid = allowed / "mid.txt"
    mid.symlink_to(outside)
    chain = allowed / "chain.txt"
    chain.symlink_to(mid)
    with pytest.raises(EvidenceError, match="outside scope"):
        source.path_info(str(chain))


def test_path_info_returns_bounded_non_symlink_following_directory_walk_inside_scope_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    (root / "a.log").write_bytes(b"abc")
    sub = root / "sub"
    sub.mkdir()
    (sub / "b.log").write_bytes(b"12345")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"SECRET")
    # symlinked dir should not be followed
    (root / "linkdir").symlink_to(outside)
    # symlinked file should not contribute as followed dir content; only lstat size if counted
    (root / "linkfile").symlink_to(outside / "secret.txt")

    source = _source(tmp_path, scope_roots=[str(root)])
    info = source.path_info(str(root))
    assert info["exists"] is True
    assert info["is_dir"] is True
    # only real files a.log + b.log = 8 bytes
    assert info["size_bytes"] == 8


def test_path_info_directory_walk_refuses_outside_scope_root(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "a.txt").write_bytes(b"abc")
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    source = _source(tmp_path, scope_roots=[str(allowed)])
    with pytest.raises(EvidenceError):
        source.path_info(str(outside))


def test_path_info_directory_walk_respects_max_entries(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    for i in range(5):
        (root / f"f{i}.log").write_bytes(b"x")
    source = _source(tmp_path, scope_roots=[str(root)], max_dir_entries=2)
    with pytest.raises(EvidenceError):
        source.path_info(str(root))


def test_path_info_directory_walk_requires_scope_roots(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    (root / "a.log").write_bytes(b"abc")
    source = _source(tmp_path, scope_roots=[])
    with pytest.raises(EvidenceError):
        source.path_info(str(root))


def test_path_info_directory_walk_respects_depth_limit(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    deep = root / "a" / "b"
    deep.mkdir(parents=True)
    (deep / "c.log").write_bytes(b"abc")
    source = _source(tmp_path, scope_roots=[str(root)], max_dir_depth=1)
    with pytest.raises(EvidenceError):
        source.path_info(str(root))


def test_path_info_directory_walk_respects_deadline(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    (root / "a.log").write_bytes(b"abc")
    ticks = itertools.count(start=0.0, step=1.0)
    source = LinuxEvidenceSource(
        metrics_provider=_sample,
        command_runner=FakeRunner().run,
        process_snapshot=lambda pid: None,
        cgroup_pids_reader=lambda cg: [],
        total_ram_bytes=1024,
        scope_roots=[str(root)],
        dir_walk_deadline_s=0.1,
        monotonic=lambda: next(ticks),
    )
    with pytest.raises(EvidenceError):
        source.path_info(str(root))


def test_path_info_directory_walk_raises_on_unreadable_entry(tmp_path: Path) -> None:
    root = tmp_path / "logs"
    root.mkdir()
    (root / "a.log").write_bytes(b"abc")
    unreadable = root / "secret"
    unreadable.mkdir()
    (unreadable / "b.log").write_bytes(b"def")
    os.chmod(unreadable, 0)
    source = _source(tmp_path, scope_roots=[str(root)])
    try:
        with pytest.raises(EvidenceError):
            source.path_info(str(root))
    finally:
        os.chmod(unreadable, 0o755)


def test_path_info_missing_path_raises(tmp_path: Path) -> None:
    source = _source(tmp_path)
    with pytest.raises(EvidenceError):
        source.path_info(str(tmp_path / "missing"))


def test_backup_info_returns_checksum_matches_when_sha256_file_matches(
    tmp_path: Path,
) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text("new", encoding="utf-8")
    backup = tmp_path / "settings.yaml.bak"
    backup.write_bytes(b"old")
    digest = hashlib.sha256(b"old").hexdigest()
    (tmp_path / "settings.yaml.bak.sha256").write_text(
        f"{digest}  settings.yaml.bak\n", encoding="utf-8"
    )
    source = _source(tmp_path)
    info = source.backup_info(str(config))
    assert info["exists"] is True
    assert info["backup_path"] == str(backup)
    assert info["checksum_matches"] is True


def test_backup_info_returns_checksum_matches_false_when_sha256_differs(
    tmp_path: Path,
) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text("new", encoding="utf-8")
    backup = tmp_path / "settings.yaml.bak"
    backup.write_bytes(b"old")
    (tmp_path / "settings.yaml.bak.sha256").write_text("0" * 64 + "\n", encoding="utf-8")
    source = _source(tmp_path)
    info = source.backup_info(str(config))
    assert info["exists"] is True
    assert info["checksum_matches"] is False


def test_backup_info_omits_checksum_matches_when_sha256_missing(tmp_path: Path) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text("new", encoding="utf-8")
    (tmp_path / "settings.yaml.bak").write_bytes(b"old")
    source = _source(tmp_path)
    info = source.backup_info(str(config))
    assert info["exists"] is True
    assert "checksum_matches" not in info
    assert "checksum_ok" not in info


def test_backup_info_omits_checksum_matches_when_sha256_unreadable(tmp_path: Path) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text("new", encoding="utf-8")
    (tmp_path / "settings.yaml.bak").write_bytes(b"old")
    sha = tmp_path / "settings.yaml.bak.sha256"
    sha.write_bytes(b"not-hex\n")
    os.chmod(sha, 0)
    try:
        source = _source(tmp_path)
        info = source.backup_info(str(config))
    finally:
        os.chmod(sha, 0o644)
    assert info["exists"] is True
    assert "checksum_matches" not in info


def test_backup_info_missing_backup(tmp_path: Path) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text("new", encoding="utf-8")
    source = _source(tmp_path)
    info = source.backup_info(str(config))
    assert info["exists"] is False
    assert "checksum_matches" not in info
    assert "checksum_ok" not in info


def test_backup_info_rejects_target_outside_scope(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.yaml"
    outside.write_text("x", encoding="utf-8")
    source = _source(tmp_path, scope_roots=[str(allowed)])
    with pytest.raises(EvidenceError, match="outside scope"):
        source.backup_info(str(outside))


def test_backup_info_enforces_sha256_size_cap(tmp_path: Path) -> None:
    config = tmp_path / "settings.yaml"
    config.write_text("new", encoding="utf-8")
    (tmp_path / "settings.yaml.bak").write_bytes(b"old")
    (tmp_path / "settings.yaml.bak.sha256").write_text("a" * 500, encoding="utf-8")
    source = _source(tmp_path, max_backup_checksum_bytes=64)
    info = source.backup_info(str(config))
    assert info["exists"] is True
    assert "checksum_matches" not in info


def test_process_info_maps_unit_to_processes_via_systemctl_mainpid_and_cgroup(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "MainPID=123\nControlGroup=/shop.slice/shopapp.service\n",
                "",
            )
        }
    )
    source = _source(
        tmp_path,
        command_runner=runner.run,
        cgroup_pids_reader=lambda cg: [123, 124] if cg == "/shop.slice/shopapp.service" else [],
        process_snapshot=lambda pid: {
            123: {"pid": 123, "rss_bytes": 100 * 1024 * 1024, "cpu_pct": 1.0},
            124: {"pid": 124, "rss_bytes": 50 * 1024 * 1024, "cpu_pct": 2.0},
        }.get(pid),
        total_ram_bytes=1000 * 1024 * 1024,
    )
    info = source.process_info("shopapp.service")
    assert info["running"] is True
    assert info["process_count"] == 2
    assert info["rss_bytes"] == 150 * 1024 * 1024
    assert info["ram_pct"] == pytest.approx(15.0)
    assert info["name"] == "shopapp.service"
    assert runner.calls == [
        [
            "systemctl",
            "show",
            "-p",
            "MainPID",
            "-p",
            "ControlGroup",
            "--",
            "shopapp.service",
        ]
    ]


def test_process_info_omits_cpu_pct_when_no_real_reading_exists(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "MainPID=123\nControlGroup=/shop.slice/shopapp.service\n",
                "",
            )
        }
    )
    source = _source(
        tmp_path,
        command_runner=runner.run,
        cgroup_pids_reader=lambda cg: [123],
        process_snapshot=lambda pid: {"pid": 123, "rss_bytes": 100 * 1024 * 1024},
        total_ram_bytes=1000 * 1024 * 1024,
    )
    info = source.process_info("shopapp.service")
    assert "cpu_pct" not in info


def test_process_info_includes_cpu_pct_when_real_reading_exists(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "MainPID=123\nControlGroup=/shop.slice/shopapp.service\n",
                "",
            )
        }
    )
    source = _source(
        tmp_path,
        command_runner=runner.run,
        cgroup_pids_reader=lambda cg: [123, 124],
        process_snapshot=lambda pid: {
            123: {"pid": 123, "rss_bytes": 100 * 1024 * 1024, "cpu_pct": 1.5},
            124: {"pid": 124, "rss_bytes": 50 * 1024 * 1024, "cpu_pct": 2.0},
        }.get(pid),
        total_ram_bytes=1000 * 1024 * 1024,
    )
    info = source.process_info("shopapp.service")
    assert info["cpu_pct"] == pytest.approx(3.5)


def test_process_info_rejects_invalid_unit_name_before_systemctl(tmp_path: Path) -> None:
    runner = FakeRunner()
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.process_info("shopapp;rm -rf /")
    assert runner.calls == []


def test_process_info_rejects_dash_prefixed_unit_name_before_systemctl(tmp_path: Path) -> None:
    runner = FakeRunner()
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.process_info("-x.service")
    assert runner.calls == []


def test_process_info_rejects_non_service_unit_name_before_systemctl(tmp_path: Path) -> None:
    runner = FakeRunner()
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.process_info("shopapp")
    assert runner.calls == []


def test_process_info_parses_shuffled_key_value_lines(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "ControlGroup=/shop.slice/shopapp.service\nMainPID=321\n",
                "",
            )
        }
    )
    source = _source(
        tmp_path,
        command_runner=runner.run,
        cgroup_pids_reader=lambda cg: [321],
        process_snapshot=lambda pid: {"pid": pid, "rss_bytes": 10 * 1024 * 1024},
        total_ram_bytes=100 * 1024 * 1024,
    )
    info = source.process_info("shopapp.service")
    assert info["main_pid"] == 321
    assert info["control_group"] == "/shop.slice/shopapp.service"
    assert info["ram_pct"] == pytest.approx(10.0)


def test_process_info_missing_keys_default_safely(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "ControlGroup=\n",
                "",
            )
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.process_info("shopapp.service")


def test_default_cgroup_pids_reader_rejects_unsafe_control_group() -> None:
    with pytest.raises(EvidenceError):
        _default_cgroup_pids_reader("/../etc")
    with pytest.raises(EvidenceError):
        _default_cgroup_pids_reader("shop.slice/shopapp.service")


def test_process_info_unresolved_when_mainpid_zero_and_no_cgroup_pids(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "MainPID=0\nControlGroup=\n",
                "",
            )
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.process_info("shopapp.service")


def test_process_info_running_forking_unit_with_no_mainpid_and_no_cgroup_has_clear_error(
    tmp_path: Path,
) -> None:
    runner = FakeRunner(
        responses={
            (
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                "shopapp.service",
            ): (
                0,
                "MainPID=0\nControlGroup=\n",
                "",
            )
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError, match=r"Process not found for unit: shopapp\.service"):
        source.process_info("shopapp.service")


def test_service_state_rejects_invalid_unit_name_before_systemctl(tmp_path: Path) -> None:
    runner = FakeRunner()
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.service_state("bad name")
    assert runner.calls == []


def test_service_state_rejects_dash_prefixed_unit_name_before_systemctl(tmp_path: Path) -> None:
    runner = FakeRunner()
    source = _source(tmp_path, command_runner=runner.run)
    with pytest.raises(EvidenceError):
        source.service_state("-x.service")
    assert runner.calls == []


def test_service_state_reads_systemctl_with_argv_list(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            ("systemctl", "is-active", "--", "shopapp.service"): (0, "active\n", ""),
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
            ),
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    info = source.service_state("shopapp.service")
    assert info["name"] == "shopapp.service"
    assert info["active_state"] == "active"
    assert info["sub_state"] == "running"
    assert info["load_state"] == "loaded"
    assert info["main_pid"] == 123
    assert runner.calls == [
        ["systemctl", "is-active", "--", "shopapp.service"],
        [
            "systemctl",
            "show",
            "--property=ActiveState,SubState,MainPID,LoadState",
            "--",
            "shopapp.service",
        ],
    ]


def test_service_state_timeout_maps_to_evidence_timeout(tmp_path: Path) -> None:
    def timeout_runner(argv: list[str], *, timeout_s: float) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd=argv, timeout=timeout_s)

    source = _source(tmp_path, command_runner=timeout_runner)
    with pytest.raises(EvidenceTimeout):
        source.service_state("shopapp.service")


def test_service_state_parses_shuffled_key_value_lines(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            ("systemctl", "is-active", "--", "shopapp.service"): (0, "active\n", ""),
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "shopapp.service",
            ): (
                0,
                "LoadState=loaded\nMainPID=456\nSubState=running\nActiveState=active\n",
                "",
            ),
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    info = source.service_state("shopapp.service")
    assert info["active_state"] == "active"
    assert info["sub_state"] == "running"
    assert info["main_pid"] == 456
    assert info["load_state"] == "loaded"


def test_service_state_missing_keys_default_safely(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            ("systemctl", "is-active", "--", "shopapp.service"): (3, "inactive\n", ""),
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "shopapp.service",
            ): (
                0,
                "ActiveState=inactive\n",
                "",
            ),
        }
    )
    source = _source(tmp_path, command_runner=runner.run)
    info = source.service_state("shopapp.service")
    assert info["active_state"] == "inactive"
    assert info["sub_state"] == ""
    assert info["main_pid"] == 0
    assert info["load_state"] == ""


def test_service_state_output_cap_raises(tmp_path: Path) -> None:
    runner = FakeRunner(
        responses={
            ("systemctl", "is-active", "--", "shopapp.service"): (0, "active\n", ""),
            (
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                "shopapp.service",
            ): (
                0,
                "x" * 5000,
                "",
            ),
        }
    )
    source = _source(tmp_path, command_runner=runner.run, max_output_bytes=64)
    with pytest.raises(EvidenceError):
        source.service_state("shopapp.service")


def test_resolve_path_missing_raises(tmp_path: Path) -> None:
    source = _source(tmp_path)
    with pytest.raises(EvidenceError):
        source.resolve_path(str(tmp_path / "nope"))


def test_resolve_path_canonicalises_without_scope_check(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    source = _source(tmp_path, scope_roots=[str(allowed)])
    assert source.resolve_path(str(outside)) == str(outside.resolve())


def test_no_action_methods(tmp_path: Path) -> None:
    source = _source(tmp_path)
    forbidden = [
        "execute",
        "run_action",
        "clear_temp",
        "rotate_logs",
        "restart_application",
        "restart_service",
        "rollback_config",
        "apply",
        "fix",
    ]
    for name in forbidden:
        assert not hasattr(source, name)
