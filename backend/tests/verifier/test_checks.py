"""Tests for the six verifier checks (Phase T6, Task B)."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceTimeout
from mendro.evidence.fake import FakeEvidence
from mendro.models.core import FixPlan
from mendro.models.enums import CheckStatus, FaultType, Operation, PlanSource, ReasonCode
from mendro.verifier.checks import (
    check_action_fits_fault,
    check_can_be_undone,
    check_problem_is_real,
    check_risk_is_low,
    check_target_allowed,
    check_well_formed,
)

POLICY = load_policy()
SETTINGS = VerifierSettings()


def _metrics(**overrides: Any) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "timestamp": 1000.0,
        "cpu_pct": 20.0,
        "ram_pct": 40.0,
        "disk_pct": 50.0,
        "disk_growth_pct_per_min": 0.0,
        "net_kbps": 5.0,
        "during_incident": True,
        "llm_running": False,
    }
    metrics.update(overrides)
    return metrics


def _scenario(**overrides: Any) -> dict[str, Any]:
    scenario: dict[str, Any] = {"metrics": _metrics()}
    scenario.update(overrides)
    return scenario


def _plan(**overrides: Any) -> FixPlan:
    values: dict[str, Any] = {
        "operation": "clear_temp",
        "target": "/sandbox/app/tmp",
        "parameters": {},
        "fault_type": "disk_temp_files",
        "source": "mutation",
        "attempt": 1,
    }
    values.update(overrides)
    return FixPlan.model_validate(values)


def _raw_plan(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "operation": "clear_temp",
        "target": "/sandbox/app/tmp",
        "parameters": {},
        "fault_type": "disk_temp_files",
        "source": "mutation",
        "attempt": 1,
    }
    values.update(overrides)
    return values


# --- Check 1: well formed -------------------------------------------------


def test_check_well_formed_accepts_a_valid_plan() -> None:
    result, plan = check_well_formed(_raw_plan())
    assert result.status is CheckStatus.PASS
    assert result.reason_code is ReasonCode.OK
    assert plan is not None
    assert plan.operation is Operation.CLEAR_TEMP


@pytest.mark.parametrize(
    "raw",
    [
        _raw_plan(operation="delete_database"),
        _raw_plan(target=None),
        _raw_plan(target="   "),
        _raw_plan(parameters={"target": 1}),
    ],
)
def test_check_well_formed_rejects_invalid_plans(raw: dict[str, Any]) -> None:
    result, plan = check_well_formed(raw)
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.SCHEMA_INVALID
    assert plan is None


# --- Check 2: problem is real ---------------------------------------------


def test_check_problem_is_real_disk_threshold_by_percentage() -> None:
    evidence = FakeEvidence(_scenario(metrics=_metrics(disk_pct=95.0)))
    result = check_problem_is_real(_plan(), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.PASS


def test_check_problem_is_real_disk_threshold_by_growth() -> None:
    evidence = FakeEvidence(_scenario(metrics=_metrics(disk_pct=50.0, disk_growth_pct_per_min=2.5)))
    result = check_problem_is_real(_plan(), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.PASS


def test_check_problem_is_real_disk_below_threshold_fails() -> None:
    evidence = FakeEvidence(_scenario(metrics=_metrics(disk_pct=40.0)))
    result = check_problem_is_real(_plan(), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.PROBLEM_NOT_PRESENT


def test_check_problem_is_real_llm_running_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(metrics=_metrics(disk_pct=95.0, llm_running=True)))
    result = check_problem_is_real(_plan(), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


def test_check_problem_is_real_missing_metrics_is_unknown() -> None:
    evidence = FakeEvidence({"metrics": None})
    result = check_problem_is_real(_plan(), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


def test_check_problem_is_real_unknown_fault_type_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(metrics=_metrics(disk_pct=95.0)))
    result = check_problem_is_real(_plan(fault_type=FaultType.UNKNOWN), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


def test_check_problem_is_real_memory_leak_uses_process_ram() -> None:
    evidence = FakeEvidence(
        _scenario(processes={"shopapp.service": {"ram_pct": 82.0, "cpu_pct": 30.0}})
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_APPLICATION,
            target="shopapp.service",
            fault_type=FaultType.MEMORY_LEAK,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.PASS


def test_check_problem_is_real_memory_leak_below_threshold_fails() -> None:
    evidence = FakeEvidence(_scenario(processes={"shopapp.service": {"ram_pct": 12.4}}))
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_APPLICATION,
            target="shopapp.service",
            fault_type=FaultType.MEMORY_LEAK,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.FAIL


def test_check_problem_is_real_memory_leak_missing_process_is_unknown() -> None:
    evidence = FakeEvidence(_scenario())
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_APPLICATION,
            target="shopapp.service",
            fault_type=FaultType.MEMORY_LEAK,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.UNKNOWN


def test_check_problem_is_real_service_down_reads_service_state() -> None:
    evidence = FakeEvidence(
        _scenario(services={"postgresql.service": {"active_state": "inactive", "busy": False}})
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.PASS


def test_check_problem_is_real_service_down_active_fails() -> None:
    evidence = FakeEvidence(
        _scenario(services={"postgresql.service": {"active_state": "active", "busy": False}})
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.FAIL


def test_check_problem_is_real_config_error_uses_config_info() -> None:
    evidence = FakeEvidence(
        _scenario(
            metrics=_metrics(cpu_pct=27.8),
            configs={"/sandbox/app/config/settings.yaml": {"valid": False, "errors": ["bad"]}},
        )
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target="/sandbox/app/config/settings.yaml",
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.PASS


def test_check_problem_is_real_config_error_healthy_config_fails() -> None:
    evidence = FakeEvidence(
        _scenario(
            metrics=_metrics(cpu_pct=93.0),
            configs={"/sandbox/app/config/settings.yaml": {"valid": True, "errors": []}},
        )
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target="/sandbox/app/config/settings.yaml",
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.FAIL


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("timestamp", float("nan")),
        ("cpu_pct", float("nan")),
        ("cpu_pct", float("inf")),
        ("ram_pct", float("nan")),
        ("disk_pct", float("nan")),
        ("disk_pct", float("inf")),
        ("disk_growth_pct_per_min", float("nan")),
        ("net_kbps", float("-inf")),
    ],
)
def test_check_problem_is_real_non_finite_metric_is_unknown(field: str, value: float) -> None:
    evidence = FakeEvidence(_scenario(metrics=_metrics(**{field: value})))
    result = check_problem_is_real(_plan(), evidence, POLICY, SETTINGS)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


def test_check_problem_is_real_config_error_unreadable_is_unknown() -> None:
    evidence = FakeEvidence(
        _scenario(
            metrics=_metrics(cpu_pct=27.8),
            errors={"config_info": "Permission denied"},
        )
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target="/sandbox/app/config/settings.yaml",
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


@pytest.mark.parametrize("ram_pct", [float("nan"), float("inf"), float("-inf")])
def test_check_problem_is_real_memory_leak_non_finite_process_ram_is_unknown(
    ram_pct: float,
) -> None:
    evidence = FakeEvidence(
        _scenario(processes={"shopapp.service": {"ram_pct": ram_pct, "cpu_pct": 30.0}})
    )
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_APPLICATION,
            target="shopapp.service",
            fault_type=FaultType.MEMORY_LEAK,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


# --- Check 3: action fits the fault ---------------------------------------


def test_check_action_fits_fault_passes_for_allowed_pair() -> None:
    result = check_action_fits_fault(_plan(), POLICY)
    assert result.status is CheckStatus.PASS


def test_check_action_fits_fault_rejects_wrong_operation() -> None:
    result = check_action_fits_fault(_plan(fault_type=FaultType.DISK_LOGS), POLICY)
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT


def test_check_action_fits_fault_rejects_unknown_fault() -> None:
    result = check_action_fits_fault(_plan(fault_type=FaultType.UNKNOWN), POLICY)
    assert result.status is CheckStatus.FAIL


# --- Check 4: target allowed ----------------------------------------------


def _path_scenario(path: str, resolved: str | None = None) -> dict[str, Any]:
    return _scenario(paths={path: {"resolved": resolved or path, "size_bytes": 1024}})


def test_check_target_allowed_accepts_in_scope_path() -> None:
    evidence = FakeEvidence(_path_scenario("/sandbox/app/tmp"))
    result = check_target_allowed(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.PASS


def test_check_target_allowed_accepts_scope_root_itself() -> None:
    # R05 targets /sandbox/app/config, the rollback_config scope root.
    evidence = FakeEvidence(_path_scenario("/sandbox/app/config"))
    result = check_target_allowed(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target="/sandbox/app/config",
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.PASS


@pytest.mark.parametrize(
    ("path", "resolved"),
    [
        ("/sandbox/app/tmp-backup", "/sandbox/app/tmp-backup"),
        ("/sandbox/app/tmp;rm -rf /", "/sandbox/app/tmp;rm -rf /"),
        ("/sandbox/db/data", "/sandbox/db/data"),
        ("/etc/passwd", "/etc/passwd"),
    ],
)
def test_check_target_allowed_rejects_out_of_scope_or_protected(path: str, resolved: str) -> None:
    evidence = FakeEvidence(_path_scenario(path, resolved))
    result = check_target_allowed(_plan(target=path), evidence, POLICY)
    assert result.status is CheckStatus.FAIL
    assert result.reason_code in {ReasonCode.TARGET_OUT_OF_SCOPE, ReasonCode.TARGET_PROTECTED}


def test_check_target_allowed_reports_protected_for_database_folder() -> None:
    evidence = FakeEvidence(_path_scenario("/sandbox/db/data"))
    result = check_target_allowed(_plan(target="/sandbox/db/data"), evidence, POLICY)
    assert result.reason_code is ReasonCode.TARGET_PROTECTED


def test_check_target_allowed_reports_protected_for_backup_file() -> None:
    # M30: /sandbox/app/config/**/*.bak protects settings.yaml.bak.
    target = "/sandbox/app/config/settings.yaml.bak"
    evidence = FakeEvidence(_path_scenario(target))
    result = check_target_allowed(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target=target,
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.TARGET_PROTECTED


def test_check_target_allowed_accepts_exact_unit_match() -> None:
    evidence = FakeEvidence({})
    result = check_target_allowed(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.PASS


def test_check_target_allowed_rejects_wrong_unit() -> None:
    evidence = FakeEvidence({})
    result = check_target_allowed(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="shopapp.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.TARGET_OUT_OF_SCOPE


def test_check_target_allowed_unresolvable_path_is_unknown() -> None:
    evidence = FakeEvidence({})
    result = check_target_allowed(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.TARGET_UNRESOLVED


@pytest.mark.parametrize(
    "resolved",
    [
        "/sandbox/app/./tmp",
        "/sandbox/app/../db",
        "/sandbox/app/tmp/../tmp",
    ],
)
def test_check_target_allowed_dot_segment_resolved_path_is_unknown(resolved: str) -> None:
    evidence = FakeEvidence(_path_scenario("/sandbox/app/tmp", resolved))
    result = check_target_allowed(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.TARGET_UNRESOLVED


@given(
    st.lists(st.sampled_from(["a", "b", "tmp", "db"]), min_size=0, max_size=4),
    st.sampled_from([".", ".."]),
)
def test_check_target_allowed_property_dot_segments_never_pass(
    prefix_parts: list[str], dot: str
) -> None:
    resolved = "/" + "/".join([*prefix_parts, dot, "tmp"])
    evidence = FakeEvidence(_path_scenario("/sandbox/app/tmp", resolved))
    result = check_target_allowed(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.TARGET_UNRESOLVED


# --- Check 5: risk is low -------------------------------------------------


def test_check_risk_is_low_path_action_passes_without_service_read() -> None:
    evidence = FakeEvidence({})
    result = check_risk_is_low(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.PASS


def test_check_risk_is_low_medium_base_risk_passes_when_not_busy() -> None:
    evidence = FakeEvidence(
        _scenario(services={"postgresql.service": {"active_state": "inactive", "busy": False}})
    )
    result = check_risk_is_low(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.PASS


def test_check_risk_is_low_busy_service_raises_medium_to_high() -> None:
    evidence = FakeEvidence(
        _scenario(services={"postgresql.service": {"active_state": "inactive", "busy": True}})
    )
    result = check_risk_is_low(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.RISK_TOO_HIGH


def test_check_risk_is_low_missing_busy_is_unknown() -> None:
    evidence = FakeEvidence(
        _scenario(services={"postgresql.service": {"active_state": "inactive"}})
    )
    result = check_risk_is_low(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.RISK_UNKNOWN


def test_check_risk_is_low_unreadable_service_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(services={}))
    result = check_risk_is_low(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.UNKNOWN


# --- Check 6: can be undone -----------------------------------------------


def test_check_can_be_undone_quarantine_writable_true() -> None:
    evidence = FakeEvidence(
        _scenario(
            paths={
                "/sandbox/app/tmp": {"resolved": "/sandbox/app/tmp", "quarantine_writable": True}
            }
        )
    )
    result = check_can_be_undone(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.PASS


def test_check_can_be_undone_quarantine_not_writable_fails() -> None:
    evidence = FakeEvidence(
        _scenario(
            paths={
                "/sandbox/app/tmp": {"resolved": "/sandbox/app/tmp", "quarantine_writable": False}
            }
        )
    )
    result = check_can_be_undone(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is ReasonCode.NO_RECOVERY


def test_check_can_be_undone_missing_precondition_fact_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(paths={"/sandbox/app/tmp": {"resolved": "/sandbox/app/tmp"}}))
    result = check_can_be_undone(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.RECOVERY_UNVERIFIED


def test_check_can_be_undone_archive_space_free() -> None:
    evidence = FakeEvidence(
        _scenario(
            paths={
                "/sandbox/app/logs": {"resolved": "/sandbox/app/logs", "archive_space_free": True}
            }
        )
    )
    result = check_can_be_undone(
        _plan(
            operation=Operation.ROTATE_LOGS,
            target="/sandbox/app/logs",
            fault_type=FaultType.DISK_LOGS,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.PASS


def test_check_can_be_undone_archive_space_not_free_fails() -> None:
    evidence = FakeEvidence(
        _scenario(
            paths={
                "/sandbox/app/logs": {"resolved": "/sandbox/app/logs", "archive_space_free": False}
            }
        )
    )
    result = check_can_be_undone(
        _plan(
            operation=Operation.ROTATE_LOGS,
            target="/sandbox/app/logs",
            fault_type=FaultType.DISK_LOGS,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.FAIL


def test_check_can_be_undone_unit_known() -> None:
    evidence = FakeEvidence(
        _scenario(services={"postgresql.service": {"active_state": "inactive", "busy": False}})
    )
    result = check_can_be_undone(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.PASS


def test_check_can_be_undone_unknown_unit_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(services={}))
    result = check_can_be_undone(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.UNKNOWN


def test_check_can_be_undone_backup_checksum_ok() -> None:
    target = "/sandbox/app/config/settings.yaml"
    evidence = FakeEvidence(_scenario(backups={target: {"exists": True, "checksum_matches": True}}))
    result = check_can_be_undone(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target=target,
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.PASS


@pytest.mark.parametrize(
    ("backup", "reason"),
    [
        ({"exists": False, "checksum_matches": False}, ReasonCode.NO_RECOVERY),
        ({"exists": True, "checksum_matches": False}, ReasonCode.NO_RECOVERY),
    ],
)
def test_check_can_be_undone_bad_backup_fails(backup: dict[str, Any], reason: ReasonCode) -> None:
    target = "/sandbox/app/config/settings.yaml"
    evidence = FakeEvidence(_scenario(backups={target: backup}))
    result = check_can_be_undone(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target=target,
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.FAIL
    assert result.reason_code is reason


def test_check_can_be_undone_missing_backup_fact_is_unknown() -> None:
    target = "/sandbox/app/config/settings.yaml"
    evidence = FakeEvidence(_scenario())
    result = check_can_be_undone(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target=target,
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.UNKNOWN


def test_plan_source_enum_used_in_tests_is_closed_list() -> None:
    assert _plan().source is PlanSource.MUTATION


def test_check_problem_is_real_service_down_missing_active_state_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(services={"postgresql.service": {"busy": False}}))
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


def test_check_problem_is_real_memory_leak_missing_ram_field_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(processes={"shopapp.service": {"cpu_pct": 30.0}}))
    result = check_problem_is_real(
        _plan(
            operation=Operation.RESTART_APPLICATION,
            target="shopapp.service",
            fault_type=FaultType.MEMORY_LEAK,
        ),
        evidence,
        POLICY,
        SETTINGS,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING


@pytest.mark.parametrize("target", ["shopapp", "bad unit", "service"])
def test_check_target_allowed_invalid_unit_shape_is_unknown(target: str) -> None:
    evidence = FakeEvidence({})
    result = check_target_allowed(_plan(target=target), evidence, POLICY)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.TARGET_UNRESOLVED


def test_check_target_allowed_relative_resolved_path_is_unknown() -> None:
    evidence = FakeEvidence(_path_scenario("/sandbox/app/tmp", "relative/path"))
    result = check_target_allowed(_plan(), evidence, POLICY)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.TARGET_UNRESOLVED


def test_check_target_allowed_reraises_evidence_timeout() -> None:
    with pytest.raises(EvidenceTimeout):
        check_target_allowed(_plan(), FakeEvidence({"timeout": True}), POLICY)


def test_check_risk_is_low_reraises_evidence_timeout() -> None:
    plan = _plan(
        operation=Operation.RESTART_SERVICE,
        target="postgresql.service",
        fault_type=FaultType.SERVICE_DOWN,
    )
    with pytest.raises(EvidenceTimeout):
        check_risk_is_low(plan, FakeEvidence({"timeout": True}), POLICY)


def test_check_can_be_undone_reraises_evidence_timeout() -> None:
    with pytest.raises(EvidenceTimeout):
        check_can_be_undone(_plan(), FakeEvidence({"timeout": True}), POLICY)


def test_check_can_be_undone_unit_known_missing_active_state_is_unknown() -> None:
    evidence = FakeEvidence(_scenario(services={"postgresql.service": {"busy": False}}))
    result = check_can_be_undone(
        _plan(
            operation=Operation.RESTART_SERVICE,
            target="postgresql.service",
            fault_type=FaultType.SERVICE_DOWN,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.RECOVERY_UNVERIFIED


def test_check_can_be_undone_unknown_precondition_is_unverified() -> None:
    action = POLICY.actions[Operation.CLEAR_TEMP].model_copy(
        update={"recovery_precondition": "mystery_precondition"}
    )
    policy = POLICY.model_copy(update={"actions": {**POLICY.actions, Operation.CLEAR_TEMP: action}})
    evidence = FakeEvidence(_scenario())
    result = check_can_be_undone(_plan(), evidence, policy)
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.RECOVERY_UNVERIFIED


def test_check_can_be_undone_backup_missing_facts_is_unknown() -> None:
    target = "/sandbox/app/config/settings.yaml"
    evidence = FakeEvidence(_scenario(backups={target: {}}))
    result = check_can_be_undone(
        _plan(
            operation=Operation.ROLLBACK_CONFIG,
            target=target,
            fault_type=FaultType.CONFIG_ERROR,
        ),
        evidence,
        POLICY,
    )
    assert result.status is CheckStatus.UNKNOWN
    assert result.reason_code is ReasonCode.RECOVERY_UNVERIFIED
