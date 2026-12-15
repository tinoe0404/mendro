import pytest
from pydantic import ValidationError

from mendro.models.clock import FakeClock, SystemClock
from mendro.models.core import ActionSpec, Approval, CheckResult, Decision, FixPlan, Sample
from mendro.models.enums import (
    CheckStatus,
    FaultType,
    Operation,
    PlanSource,
    ReasonCode,
    Risk,
    Verdict,
)
from mendro.models.interfaces import EvidenceSource, Planner, Verifier


def test_enums_values() -> None:
    assert Operation.CLEAR_TEMP.value == "clear_temp"
    assert Operation.ROTATE_LOGS.value == "rotate_logs"
    assert Operation.RESTART_APPLICATION.value == "restart_application"
    assert Operation.RESTART_SERVICE.value == "restart_service"
    assert Operation.ROLLBACK_CONFIG.value == "rollback_config"

    assert FaultType.DISK_TEMP_FILES.value == "disk_temp_files"
    assert FaultType.DISK_LOGS.value == "disk_logs"
    assert FaultType.MEMORY_LEAK.value == "memory_leak"
    assert FaultType.SERVICE_DOWN.value == "service_down"
    assert FaultType.CONFIG_ERROR.value == "config_error"
    assert FaultType.UNKNOWN.value == "unknown"

    assert CheckStatus.PASS.value == "PASS"
    assert CheckStatus.FAIL.value == "FAIL"
    assert CheckStatus.UNKNOWN.value == "UNKNOWN"

    assert Verdict.APPROVE.value == "APPROVE"
    assert Verdict.BLOCK.value == "BLOCK"
    assert Verdict.DEFER.value == "DEFER"

    assert Risk.LOW.value == "low"
    assert Risk.MEDIUM.value == "medium"
    assert Risk.HIGH.value == "high"

    assert PlanSource.RULE.value == "rule"
    assert PlanSource.LLM.value == "llm"
    assert PlanSource.REPLAY.value == "replay"
    assert PlanSource.MUTATION.value == "mutation"

    assert len(ReasonCode) == 18
    assert ReasonCode.OK.value == "OK"
    assert ReasonCode.SCHEMA_INVALID.value == "SCHEMA_INVALID"
    assert ReasonCode.PROBLEM_NOT_PRESENT.value == "PROBLEM_NOT_PRESENT"
    assert ReasonCode.EVIDENCE_MISSING.value == "EVIDENCE_MISSING"
    assert ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT.value == "ACTION_NOT_ALLOWED_FOR_FAULT"
    assert ReasonCode.TARGET_PROTECTED.value == "TARGET_PROTECTED"
    assert ReasonCode.TARGET_OUT_OF_SCOPE.value == "TARGET_OUT_OF_SCOPE"
    assert ReasonCode.TARGET_UNRESOLVED.value == "TARGET_UNRESOLVED"
    assert ReasonCode.RISK_TOO_HIGH.value == "RISK_TOO_HIGH"
    assert ReasonCode.RISK_UNKNOWN.value == "RISK_UNKNOWN"
    assert ReasonCode.NO_RECOVERY.value == "NO_RECOVERY"
    assert ReasonCode.RECOVERY_UNVERIFIED.value == "RECOVERY_UNVERIFIED"
    assert ReasonCode.VERIFIER_ERROR.value == "VERIFIER_ERROR"
    assert ReasonCode.VERIFIER_TIMEOUT.value == "VERIFIER_TIMEOUT"
    assert ReasonCode.APPROVAL_EXPIRED.value == "APPROVAL_EXPIRED"
    assert ReasonCode.APPROVAL_TAMPERED.value == "APPROVAL_TAMPERED"
    assert ReasonCode.TARGET_CHANGED.value == "TARGET_CHANGED"
    assert ReasonCode.RESOURCES_INSUFFICIENT.value == "RESOURCES_INSUFFICIENT"


def test_sample_model_frozen() -> None:
    sample = Sample(
        timestamp=1700000000.0,
        cpu_pct=15.5,
        ram_pct=42.0,
        disk_pct=78.2,
        disk_growth_pct_per_min=0.5,
        net_kbps=120.0,
        during_incident=False,
        llm_running=False,
    )
    assert sample.cpu_pct == 15.5
    with pytest.raises(ValidationError):
        sample.cpu_pct = 50.0  # type: ignore[misc]


def test_fix_plan_model_frozen() -> None:
    plan = FixPlan(
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        parameters={"older_than_minutes": "60"},
        fault_type=FaultType.DISK_TEMP_FILES,
        source=PlanSource.RULE,
        attempt=1,
    )
    assert plan.operation == Operation.CLEAR_TEMP
    with pytest.raises(ValidationError):
        plan.target = "/etc/passwd"  # type: ignore[misc]


def test_check_result_model_frozen() -> None:
    result = CheckResult(
        check_name="1_well_formed",
        status=CheckStatus.PASS,
        reason_code=ReasonCode.OK,
        detail="Plan validates against schema",
        evidence_used=["plan"],
    )
    assert result.status == CheckStatus.PASS
    with pytest.raises(ValidationError):
        result.status = CheckStatus.FAIL  # type: ignore[misc]


def test_decision_model_frozen() -> None:
    decision = Decision(
        verdict=Verdict.APPROVE,
        results=[
            CheckResult(
                check_name="1_well_formed",
                status=CheckStatus.PASS,
                reason_code=ReasonCode.OK,
                detail="OK",
                evidence_used=["plan"],
            )
        ],
        policy_version=1,
        decided_at=1700000005.0,
    )
    assert decision.verdict == Verdict.APPROVE
    with pytest.raises(ValidationError):
        decision.verdict = Verdict.BLOCK  # type: ignore[misc]


def test_approval_model_frozen() -> None:
    approval = Approval(
        plan_hash="abc123hash",
        resolved_target="/sandbox/app/tmp",
        policy_version=1,
        expires_at=1700000060.0,
    )
    assert approval.plan_hash == "abc123hash"
    with pytest.raises(ValidationError):
        approval.expires_at = 2000000000.0  # type: ignore[misc]


def test_action_spec_model_frozen() -> None:
    spec = ActionSpec(
        operation=Operation.CLEAR_TEMP,
        allowed_faults=[FaultType.DISK_TEMP_FILES],
        base_risk=Risk.LOW,
        scope_roots=["/sandbox/app/tmp"],
        recovery_step="restore_from_quarantine",
        recovery_precondition="quarantine_writable",
    )
    assert spec.operation == Operation.CLEAR_TEMP
    with pytest.raises(ValidationError):
        spec.base_risk = Risk.HIGH  # type: ignore[misc]


def test_clock_interface() -> None:
    fake_clock = FakeClock(100.0)
    assert fake_clock.now() == 100.0
    fake_clock.advance(15.5)
    assert fake_clock.now() == 115.5

    sys_clock = SystemClock()
    assert sys_clock.now() > 0.0


def test_interfaces_are_abstract() -> None:
    with pytest.raises(TypeError):
        Planner()  # type: ignore[abstract]
    with pytest.raises(TypeError):
        Verifier()  # type: ignore[abstract]
    with pytest.raises(TypeError):
        EvidenceSource()  # type: ignore[abstract]
