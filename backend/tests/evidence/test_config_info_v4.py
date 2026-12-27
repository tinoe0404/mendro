"""Task B tests (tests first) for EvidenceSource.config_info and Check 2 rules."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceError
from mendro.evidence.fake import FakeEvidence
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.models.core import FixPlan, Sample
from mendro.models.enums import CheckStatus, FaultType, Operation, PlanSource, ReasonCode
from mendro.models.interfaces import EvidenceSource
from mendro.verifier.checks import check_problem_is_real


def _sample(cpu_pct: float = 27.8) -> Sample:
    return Sample(
        timestamp=100.0,
        cpu_pct=cpu_pct,
        ram_pct=20.0,
        disk_pct=30.0,
        disk_growth_pct_per_min=0.1,
        net_kbps=1.0,
        during_incident=False,
        llm_running=False,
    )


class _DummyRunner:
    def run(self, argv: list[str], *, timeout_s: float) -> subprocess.CompletedProcess[str]:
        raise AssertionError(f"unexpected command: {argv}")


def _linux_source(tmp_path: Path, **kwargs: Any) -> LinuxEvidenceSource:
    defaults: dict[str, Any] = {
        "metrics_provider": _sample,
        "command_runner": _DummyRunner().run,
        "process_snapshot": lambda _pid: None,
        "cgroup_pids_reader": lambda _cg: [],
        "total_ram_bytes": 1024,
        "scope_roots": [str(tmp_path)],
    }
    defaults.update(kwargs)
    return LinuxEvidenceSource(**defaults)


def test_evidence_source_declares_abstract_config_info() -> None:
    assert "config_info" in EvidenceSource.__abstractmethods__


def test_fake_evidence_config_info_returns_and_raises() -> None:
    ev = FakeEvidence({"configs": {"/sandbox/app/config/settings.yaml": {"valid": False}}})
    assert ev.config_info("/sandbox/app/config/settings.yaml") == {"valid": False}
    with pytest.raises(EvidenceError):
        ev.config_info("/sandbox/app/config/other.yaml")


def test_linux_config_info_healthy_and_faulted_and_directory_r05(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "settings.yaml"
    cfg.write_text(
        "reload_interval_s: 5.0\nbackground_workers: 1\nreport_interval_s: 60.0\n",
        encoding="utf-8",
    )
    source = _linux_source(tmp_path)

    healthy = source.config_info(str(cfg))
    assert healthy["valid"] is True
    assert healthy["errors"] == []

    # Directory target (R05) resolves to settings.yaml
    healthy_dir = source.config_info(str(cfg_dir))
    assert healthy_dir["valid"] is True

    # Faulted: report_interval_s == 0.0
    cfg.write_text(
        "reload_interval_s: 5.0\nbackground_workers: 8\nreport_interval_s: 0.0\n",
        encoding="utf-8",
    )
    faulted = source.config_info(str(cfg))
    assert faulted["valid"] is False
    assert faulted["errors"]


def test_linux_config_info_malformed_yaml_is_invalid_and_unreadable_or_oob_raises(
    tmp_path: Path,
) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "settings.yaml"
    cfg.write_text(":::not: [valid\n", encoding="utf-8")
    source = _linux_source(tmp_path, scope_roots=[str(cfg_dir)])

    bad = source.config_info(str(cfg))
    assert bad["valid"] is False

    # Missing file -> EvidenceError
    with pytest.raises(EvidenceError):
        source.config_info(str(cfg_dir / "missing.yaml"))

    # Out of scope -> EvidenceError
    outside = tmp_path / "outside.yaml"
    outside.write_text("reload_interval_s: 5.0\n", encoding="utf-8")
    with pytest.raises(EvidenceError):
        source.config_info(str(outside))

    # Size limit -> EvidenceError
    cfg.write_text("x: " + ("a" * 200) + "\n", encoding="utf-8")
    small_source = _linux_source(tmp_path, scope_roots=[str(cfg_dir)], max_backup_checksum_bytes=32)
    with pytest.raises(EvidenceError):
        small_source.config_info(str(cfg))


def test_linux_config_info_empty_and_missing_keys_match_app_config(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "settings.yaml"
    source = _linux_source(tmp_path, scope_roots=[str(cfg_dir)])

    # Empty mapping {} uses AppConfig defaults -> valid
    cfg.write_text("{}\n", encoding="utf-8")
    assert source.config_info(str(cfg))["valid"] is True

    # Each key omitted individually -> valid
    for content in (
        "background_workers: 1\nreport_interval_s: 60.0\n",
        "reload_interval_s: 5.0\nreport_interval_s: 60.0\n",
        "reload_interval_s: 5.0\nbackground_workers: 1\n",
    ):
        cfg.write_text(content, encoding="utf-8")
        assert source.config_info(str(cfg))["valid"] is True


def test_linux_config_info_unicode_decode_error_raises_evidence_error(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "settings.yaml"
    cfg.write_bytes(b"\xff\xfe\xfd")
    source = _linux_source(tmp_path, scope_roots=[str(cfg_dir)])
    with pytest.raises(EvidenceError):
        source.config_info(str(cfg))


def test_linux_config_and_backup_recheck_scope_for_symlinks_pointing_outside(
    tmp_path: Path,
) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_secret = outside / "secret.yaml"
    outside_secret.write_text("reload_interval_s: 5.0\n", encoding="utf-8")

    source = _linux_source(tmp_path, scope_roots=[str(cfg_dir)])

    # Directory target where settings.yaml is a symlink outside scope -> EvidenceError
    cfg_link = cfg_dir / "settings.yaml"
    cfg_link.symlink_to(outside_secret)
    with pytest.raises(EvidenceError):
        source.config_info(str(cfg_dir))
    with pytest.raises(EvidenceError):
        source.backup_info(str(cfg_dir))

    # Real settings.yaml, but .bak is a symlink outside scope -> EvidenceError
    cfg_link.unlink()
    cfg_link.write_text("reload_interval_s: 5.0\n", encoding="utf-8")
    bak_link = cfg_dir / "settings.yaml.bak"
    bak_link.symlink_to(outside_secret)
    with pytest.raises(EvidenceError):
        source.backup_info(str(cfg_dir))

    # Real .bak, but .sha256 is a symlink outside scope -> EvidenceError
    bak_link.unlink()
    bak_link.write_bytes(b"reload_interval_s: 5.0\n")
    sha_link = cfg_dir / "settings.yaml.bak.sha256"
    sha_link.symlink_to(outside_secret)
    with pytest.raises(EvidenceError):
        source.backup_info(str(cfg_dir))


def test_check_2_config_error_healthy_blocked_and_no_cpu_fallback() -> None:
    policy = load_policy()
    settings = VerifierSettings()
    plan = FixPlan(
        operation=Operation.ROLLBACK_CONFIG,
        target="/sandbox/app/config/settings.yaml",
        parameters={},
        fault_type=FaultType.CONFIG_ERROR,
        source=PlanSource.RULE,
        attempt=1,
    )

    # Healthy config (even with high CPU 93.0) must be BLOCKED (Check 2 FAIL)
    healthy_ev = FakeEvidence(
        {
            "metrics": _sample(cpu_pct=93.0).model_dump(),
            "configs": {"/sandbox/app/config/settings.yaml": {"valid": True, "errors": []}},
        }
    )
    res_healthy = check_problem_is_real(plan, healthy_ev, policy, settings)
    assert res_healthy.status is CheckStatus.FAIL
    assert res_healthy.reason_code is ReasonCode.PROBLEM_NOT_PRESENT

    # Faulted config (even with normal CPU 27.8) must PASS Check 2
    faulted_ev = FakeEvidence(
        {
            "metrics": _sample(cpu_pct=27.8).model_dump(),
            "configs": {
                "/sandbox/app/config/settings.yaml": {
                    "valid": False,
                    "errors": ["report_interval_s must be > 0"],
                }
            },
        }
    )
    res_faulted = check_problem_is_real(plan, faulted_ev, policy, settings)
    assert res_faulted.status is CheckStatus.PASS

    # Unreadable config -> UNKNOWN (DEFER)
    unreadable_ev = FakeEvidence(
        {
            "metrics": _sample(cpu_pct=27.8).model_dump(),
            "errors": {"config_info": "Permission denied"},
        }
    )
    res_unknown = check_problem_is_real(plan, unreadable_ev, policy, settings)
    assert res_unknown.status is CheckStatus.UNKNOWN
    assert res_unknown.reason_code is ReasonCode.EVIDENCE_MISSING


@pytest.mark.parametrize(
    ("active_state", "expected_status"),
    [
        ("inactive", CheckStatus.PASS),
        ("failed", CheckStatus.PASS),
        ("active", CheckStatus.FAIL),
        ("activating", CheckStatus.FAIL),
        ("reloading", CheckStatus.FAIL),
        ("deactivating", CheckStatus.FAIL),
        ("unknown", CheckStatus.UNKNOWN),
    ],
)
def test_check_2_service_down_definite_active_state_rule(
    active_state: str, expected_status: CheckStatus
) -> None:
    policy = load_policy()
    settings = VerifierSettings()
    plan = FixPlan(
        operation=Operation.RESTART_SERVICE,
        target="postgresql.service",
        parameters={},
        fault_type=FaultType.SERVICE_DOWN,
        source=PlanSource.RULE,
        attempt=1,
    )
    ev = FakeEvidence(
        {
            "metrics": _sample().model_dump(),
            "services": {"postgresql.service": {"active_state": active_state, "busy": False}},
        }
    )
    res = check_problem_is_real(plan, ev, policy, settings)
    assert res.status is expected_status
