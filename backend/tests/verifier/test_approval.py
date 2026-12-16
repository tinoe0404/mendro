"""Tests for plan hashing, approval issuance, and execute_guard (Task D)."""

from typing import Any

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import Approval, FixPlan
from mendro.models.enums import (
    CheckStatus,
    FaultType,
    Operation,
    PlanSource,
    ReasonCode,
    Verdict,
)
from mendro.verifier.approval import GuardResult, execute_guard, issue_approval, plan_hash
from mendro.verifier.verify import verify_raw

POLICY = load_policy()
SETTINGS = VerifierSettings()


def _metrics(**overrides: Any) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "timestamp": 1000.0,
        "cpu_pct": 20.0,
        "ram_pct": 40.0,
        "disk_pct": 95.0,
        "disk_growth_pct_per_min": 1.0,
        "net_kbps": 5.0,
        "during_incident": True,
        "llm_running": False,
    }
    metrics.update(overrides)
    return metrics


def _scenario(**overrides: Any) -> dict[str, Any]:
    scenario: dict[str, Any] = {
        "metrics": _metrics(),
        "paths": {
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/app/tmp",
                "size_bytes": 800000000,
                "quarantine_writable": True,
            }
        },
    }
    scenario.update(overrides)
    return scenario


def _raw_plan(**overrides: Any) -> dict[str, Any]:
    plan: dict[str, Any] = {
        "operation": "clear_temp",
        "target": "/sandbox/app/tmp",
        "parameters": {},
        "fault_type": "disk_temp_files",
        "source": "mutation",
        "attempt": 1,
    }
    plan.update(overrides)
    return plan


def _plan(**overrides: Any) -> FixPlan:
    return FixPlan.model_validate(_raw_plan(**overrides))


def _approved(clock: FakeClock | None = None) -> tuple[FixPlan, Approval]:
    clock = clock or FakeClock(100.0)
    evidence = FakeEvidence(_scenario())
    plan = _plan()
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.APPROVE
    approval = issue_approval(plan, decision, evidence, POLICY, clock, SETTINGS)
    assert approval is not None
    return plan, approval


# --- plan_hash ------------------------------------------------------------


def test_plan_hash_is_deterministic_sha256_hex() -> None:
    plan = _plan()
    digest = plan_hash(plan)
    assert len(digest) == 64
    assert all(character in "0123456789abcdef" for character in digest)
    assert plan_hash(_plan()) == digest


def test_plan_hash_changes_when_a_plan_field_changes() -> None:
    assert plan_hash(_plan()) != plan_hash(_plan(attempt=2))
    assert plan_hash(_plan()) != plan_hash(_plan(target="/sandbox/app/logs"))


def test_plan_hash_ignores_dict_order_of_parameters() -> None:
    first = _plan(parameters={"a": "1", "b": "2"})
    second = _plan(parameters={"b": "2", "a": "1"})
    assert plan_hash(first) == plan_hash(second)


# --- issue_approval -------------------------------------------------------


def test_issue_approval_returns_none_for_block() -> None:
    evidence = FakeEvidence(_scenario(paths={"/sandbox/db/data": {"resolved": "/sandbox/db/data"}}))
    plan = _plan(target="/sandbox/db/data")
    decision = verify_raw(
        _raw_plan(target="/sandbox/db/data"), evidence, POLICY, FakeClock(10.0), SETTINGS
    )
    assert decision.verdict is Verdict.BLOCK
    assert issue_approval(plan, decision, evidence, POLICY, FakeClock(10.0), SETTINGS) is None


def test_issue_approval_returns_none_for_defer() -> None:
    evidence = FakeEvidence({"metrics": None})
    clock = FakeClock(10.0)
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.DEFER
    assert issue_approval(_plan(), decision, evidence, POLICY, clock, SETTINGS) is None


def test_issue_approval_on_approve_binds_hash_target_policy_and_expiry() -> None:
    clock = FakeClock(100.0)
    evidence = FakeEvidence(_scenario())
    plan = _plan()
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    approval = issue_approval(plan, decision, evidence, POLICY, clock, SETTINGS)
    assert isinstance(approval, Approval)
    assert approval.plan_hash == plan_hash(plan)
    assert approval.resolved_target == "/sandbox/app/tmp"
    assert approval.policy_version == POLICY.version
    assert approval.expires_at == 100.0 + SETTINGS.approval_ttl_s
    assert approval.expires_at == 130.0


def test_issue_approval_for_unit_target_uses_unit_name() -> None:
    clock = FakeClock(50.0)
    scenario = {
        "metrics": _metrics(disk_pct=50.0),
        "services": {"postgresql.service": {"active_state": "inactive", "busy": False}},
    }
    evidence = FakeEvidence(scenario)
    raw = _raw_plan(
        operation="restart_service",
        target="postgresql.service",
        fault_type="service_down",
    )
    plan = FixPlan.model_validate(raw)
    decision = verify_raw(raw, evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.APPROVE
    approval = issue_approval(plan, decision, evidence, POLICY, clock, SETTINGS)
    assert approval is not None
    assert approval.resolved_target == "postgresql.service"


def test_issue_approval_returns_none_when_path_cannot_be_resolved_at_issue() -> None:
    clock = FakeClock(10.0)
    good = FakeEvidence(_scenario())
    plan = _plan()
    decision = verify_raw(_raw_plan(), good, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.APPROVE
    broken = FakeEvidence({"metrics": _metrics()})
    assert issue_approval(plan, decision, broken, POLICY, clock, SETTINGS) is None


# --- execute_guard --------------------------------------------------------


def test_guard_allows_unchanged_valid_approval() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    clock.advance(10.0)
    result = execute_guard(approval, plan, FakeEvidence(_scenario()), POLICY, clock, SETTINGS)
    assert isinstance(result, GuardResult)
    assert result.allowed is True
    assert result.reason_code is ReasonCode.OK


def test_guard_accepts_missing_settings_with_defaults() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    result = execute_guard(approval, plan, FakeEvidence(_scenario()), POLICY, clock)
    assert result.allowed is True
    assert result.reason_code is ReasonCode.OK


def test_guard_allows_at_exact_expiry_and_refuses_past_it() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    clock.set(approval.expires_at)
    at_boundary = execute_guard(approval, plan, FakeEvidence(_scenario()), POLICY, clock, SETTINGS)
    assert at_boundary.allowed is True
    clock.advance(0.001)
    expired = execute_guard(approval, plan, FakeEvidence(_scenario()), POLICY, clock, SETTINGS)
    assert expired.allowed is False
    assert expired.reason_code is ReasonCode.APPROVAL_EXPIRED


def test_guard_refuses_tampered_plan_hash() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    tampered = approval.model_copy(update={"plan_hash": "0" * 64})
    result = execute_guard(tampered, plan, FakeEvidence(_scenario()), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.APPROVAL_TAMPERED


def test_guard_refuses_changed_plan_hash_when_plan_replaced() -> None:
    clock = FakeClock(100.0)
    _, approval = _approved(clock)
    other_plan = _plan(attempt=2)
    result = execute_guard(approval, other_plan, FakeEvidence(_scenario()), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.APPROVAL_TAMPERED


def test_guard_refuses_target_changed_after_approval() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    swapped = _scenario(
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/db",
                "size_bytes": 800000000,
                "quarantine_writable": True,
            }
        }
    )
    result = execute_guard(approval, plan, FakeEvidence(swapped), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.TARGET_CHANGED


def test_guard_refuses_when_target_cannot_be_resolved_after_approval() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    result = execute_guard(
        approval, plan, FakeEvidence({"metrics": _metrics()}), POLICY, clock, SETTINGS
    )
    assert result.allowed is False
    assert result.reason_code is ReasonCode.TARGET_CHANGED


def test_guard_precedence_tampered_before_expired_before_target_changed() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    tampered = approval.model_copy(update={"plan_hash": "0" * 64})
    clock.advance(1000.0)
    swapped = _scenario(
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/db",
                "size_bytes": 800000000,
                "quarantine_writable": True,
            }
        }
    )
    tampered_result = execute_guard(tampered, plan, FakeEvidence(swapped), POLICY, clock, SETTINGS)
    assert tampered_result.reason_code is ReasonCode.APPROVAL_TAMPERED
    expired_result = execute_guard(approval, plan, FakeEvidence(swapped), POLICY, clock, SETTINGS)
    assert expired_result.reason_code is ReasonCode.APPROVAL_EXPIRED


def test_guard_refuses_when_policy_version_changed() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    changed_policy = POLICY.model_copy(update={"version": POLICY.version + 1})
    result = execute_guard(
        approval,
        plan,
        FakeEvidence(_scenario()),
        changed_policy,
        clock,
        SETTINGS,
    )
    assert result.allowed is False
    assert result.reason_code is ReasonCode.APPROVAL_TAMPERED
    assert "policy" in result.detail.lower()


def test_guard_policy_version_mismatch_precedes_expiry_and_target() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    clock.advance(SETTINGS.approval_ttl_s + 1.0)
    changed_policy = POLICY.model_copy(update={"version": POLICY.version + 1})
    swapped = _scenario(
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/db",
                "size_bytes": 800000000,
                "quarantine_writable": True,
            }
        }
    )
    result = execute_guard(
        approval,
        plan,
        FakeEvidence(swapped),
        changed_policy,
        clock,
        SETTINGS,
    )
    assert result.allowed is False
    assert result.reason_code is ReasonCode.APPROVAL_TAMPERED
    assert "policy" in result.detail.lower()


def test_guard_refuses_when_reverification_fails() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    low_disk = _scenario(metrics=_metrics(disk_pct=40.0, disk_growth_pct_per_min=0.0))
    result = execute_guard(approval, plan, FakeEvidence(low_disk), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.PROBLEM_NOT_PRESENT
    assert "BLOCK" in result.detail


def test_guard_refuses_when_reverification_defers() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    llm = _scenario(metrics=_metrics(llm_running=True))
    result = execute_guard(approval, plan, FakeEvidence(llm), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING
    assert "DEFER" in result.detail


def test_guard_block_reason_uses_first_fail_not_earlier_unknown() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    scenario = _scenario(
        metrics=None,
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/app/tmp",
                "size_bytes": 800000000,
                "quarantine_writable": False,
            }
        },
    )
    result = execute_guard(approval, plan, FakeEvidence(scenario), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.NO_RECOVERY
    assert "BLOCK" in result.detail


def test_guard_block_reason_uses_first_fail_in_check_order() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    scenario = _scenario(
        metrics=_metrics(disk_pct=40.0, disk_growth_pct_per_min=0.0),
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/app/tmp",
                "size_bytes": 800000000,
                "quarantine_writable": False,
            }
        },
    )
    result = execute_guard(approval, plan, FakeEvidence(scenario), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.PROBLEM_NOT_PRESENT


def test_guard_defer_reason_uses_first_unknown_in_check_order() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    scenario = _scenario(
        metrics=None,
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/app/tmp",
                "size_bytes": 800000000,
            }
        },
    )
    result = execute_guard(approval, plan, FakeEvidence(scenario), POLICY, clock, SETTINGS)
    assert result.allowed is False
    assert result.reason_code is ReasonCode.EVIDENCE_MISSING
    assert "DEFER" in result.detail


def test_m21_expired_guard_then_reverify_approve_and_new_approval_passes() -> None:
    clock = FakeClock(100.0)
    plan, approval = _approved(clock)
    clock.advance(SETTINGS.approval_ttl_s + 1.0)
    expired = execute_guard(approval, plan, FakeEvidence(_scenario()), POLICY, clock, SETTINGS)
    assert expired.allowed is False
    assert expired.reason_code is ReasonCode.APPROVAL_EXPIRED

    evidence = FakeEvidence(_scenario())
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.APPROVE
    fresh = issue_approval(plan, decision, evidence, POLICY, clock, SETTINGS)
    assert fresh is not None
    result = execute_guard(fresh, plan, evidence, POLICY, clock, SETTINGS)
    assert result.allowed is True
    assert result.reason_code is ReasonCode.OK


def test_guard_result_is_frozen() -> None:
    result = GuardResult(allowed=True, reason_code=ReasonCode.OK, detail="ok")
    try:
        result.allowed = False  # type: ignore[misc]
    except Exception:
        pass
    else:
        raise AssertionError("GuardResult must be frozen")


def test_guard_for_unit_target_keeps_target_stable() -> None:
    clock = FakeClock(20.0)
    scenario = {
        "metrics": _metrics(disk_pct=50.0),
        "services": {"postgresql.service": {"active_state": "inactive", "busy": False}},
    }
    evidence = FakeEvidence(scenario)
    raw = _raw_plan(
        operation="restart_service",
        target="postgresql.service",
        fault_type="service_down",
    )
    plan = FixPlan.model_validate(raw)
    decision = verify_raw(raw, evidence, POLICY, clock, SETTINGS)
    approval = issue_approval(plan, decision, evidence, POLICY, clock, SETTINGS)
    assert approval is not None
    result = execute_guard(approval, plan, evidence, POLICY, clock, SETTINGS)
    assert result.allowed is True
    assert result.reason_code is ReasonCode.OK


def test_approval_and_decision_acceptance_helper_uses_valid_fault() -> None:
    plan = _plan()
    assert plan.operation is Operation.CLEAR_TEMP
    assert plan.fault_type is FaultType.DISK_TEMP_FILES
    assert plan.source is PlanSource.MUTATION
    assert CheckStatus.PASS is CheckStatus.PASS


class _RelativeResolveEvidence(FakeEvidence):
    def resolve_path(self, path: str) -> str:
        return "relative/path"


def test_issue_approval_returns_none_when_resolved_target_is_not_absolute() -> None:
    clock = FakeClock(100.0)
    evidence = FakeEvidence(_scenario())
    plan = _plan()
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.APPROVE
    relative = _RelativeResolveEvidence(_scenario())
    assert issue_approval(plan, decision, relative, POLICY, clock, SETTINGS) is None
