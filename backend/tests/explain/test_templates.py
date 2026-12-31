"""Tests for IncidentRecord and fixed template explanation builder (Phase T8-3)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from mendro.explain.reason_codes import (
    get_outcome_wording,
    get_reason_wording,
    get_undo_sentence,
)
from mendro.explain.record import IncidentRecord
from mendro.explain.templates import build_template_explanation
from mendro.models.core import CheckResult, Decision, FixPlan, Sample
from mendro.models.enums import (
    CheckStatus,
    FaultType,
    Operation,
    PlanSource,
    ReasonCode,
    Verdict,
)


def _sample(
    ts: float = 1700000000.0,
    *,
    disk_pct: float = 96.0,
    ram_pct: float = 40.0,
    cpu_pct: float = 25.0,
) -> Sample:
    return Sample(
        timestamp=ts,
        cpu_pct=cpu_pct,
        ram_pct=ram_pct,
        disk_pct=disk_pct,
        disk_growth_pct_per_min=1.0,
        net_kbps=10.0,
        during_incident=True,
        llm_running=False,
    )


def _plan(
    operation: Operation = Operation.CLEAR_TEMP,
    fault_type: FaultType = FaultType.DISK_TEMP_FILES,
    target: str = "/sandbox/app/tmp",
    source: PlanSource = PlanSource.RULE,
) -> FixPlan:
    return FixPlan(
        operation=operation,
        target=target,
        parameters={},
        fault_type=fault_type,
        source=source,
        attempt=1,
    )


def _decision(
    verdict: Verdict,
    results: list[CheckResult],
) -> Decision:
    return Decision(
        verdict=verdict,
        results=results,
        policy_version=1,
        decided_at=1700000010.0,
    )


def test_approve_explanation_uses_wording_json_and_marks_not_urgent() -> None:
    record = IncidentRecord(
        incident_id="INC-0001",
        machine_id="m-001",
        fault_type=FaultType.DISK_TEMP_FILES,
        opened_at=1700000000.0,
        plan=_plan(),
        decision=_decision(
            Verdict.APPROVE,
            [
                CheckResult(
                    check_name="well_formed",
                    status=CheckStatus.PASS,
                    reason_code=ReasonCode.OK,
                    detail="ok",
                )
            ],
        ),
        outcome_key="APPROVE",
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("APPROVE").owner in res.text
    assert res.urgent is False
    assert res.ai_summary is None
    assert res.ai_label is None
    assert len(res.facts_hash) == 64


def test_block_includes_all_failing_reasons_even_with_many_checks() -> None:
    reasons = [
        ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT,
        ReasonCode.TARGET_PROTECTED,
        ReasonCode.RISK_TOO_HIGH,
        ReasonCode.NO_RECOVERY,
    ]
    results = [
        CheckResult(
            check_name=f"check_{i}",
            status=CheckStatus.FAIL,
            reason_code=rc,
            detail="fail",
        )
        for i, rc in enumerate(reasons)
    ]
    record = IncidentRecord(
        incident_id="INC-0002",
        machine_id="m-001",
        fault_type=FaultType.DISK_LOGS,
        opened_at=1700000000.0,
        plan=_plan(Operation.CLEAR_TEMP, FaultType.DISK_LOGS, "/sandbox/db"),
        decision=_decision(Verdict.BLOCK, results),
        outcome_key="BLOCK",
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("BLOCK").owner in res.text
    for rc in reasons:
        assert get_reason_wording(rc).owner in res.text
    assert res.urgent is False


def test_defer_includes_unknown_reasons_including_verifier_timeout() -> None:
    results = [
        CheckResult(
            check_name="risk_is_low",
            status=CheckStatus.UNKNOWN,
            reason_code=ReasonCode.RISK_UNKNOWN,
            detail="unknown",
        ),
        CheckResult(
            check_name="timeout",
            status=CheckStatus.UNKNOWN,
            reason_code=ReasonCode.VERIFIER_TIMEOUT,
            detail="timeout",
        ),
    ]
    record = IncidentRecord(
        incident_id="INC-0003",
        machine_id="m-001",
        fault_type=FaultType.SERVICE_DOWN,
        opened_at=1700000000.0,
        plan=_plan(Operation.RESTART_SERVICE, FaultType.SERVICE_DOWN, "postgresql.service"),
        decision=_decision(Verdict.DEFER, results),
        outcome_key="DEFER",
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("DEFER").owner in res.text
    assert get_reason_wording(ReasonCode.RISK_UNKNOWN).owner in res.text
    assert get_reason_wording(ReasonCode.VERIFIER_TIMEOUT).owner in res.text


def test_no_plan_includes_resources_insufficient_when_flagged() -> None:
    record = IncidentRecord(
        incident_id="INC-0004",
        machine_id="m-001",
        fault_type=FaultType.UNKNOWN,
        opened_at=1700000000.0,
        plan=None,
        decision=None,
        outcome_key="no_plan",
        resources_insufficient=True,
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("no_plan").owner in res.text
    assert get_reason_wording(ReasonCode.RESOURCES_INSUFFICIENT).owner in res.text


def test_no_plan_without_resources_insufficient_omits_helper_skip_reason() -> None:
    record = IncidentRecord(
        incident_id="INC-0004b",
        machine_id="m-001",
        fault_type=FaultType.UNKNOWN,
        opened_at=1700000000.0,
        plan=None,
        decision=None,
        outcome_key="no_plan",
        resources_insufficient=False,
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("no_plan").owner in res.text
    assert get_reason_wording(ReasonCode.RESOURCES_INSUFFICIENT).owner not in res.text


def test_defer_includes_verifier_error_reason() -> None:
    record = IncidentRecord(
        incident_id="INC-0003b",
        machine_id="m-001",
        fault_type=FaultType.SERVICE_DOWN,
        opened_at=1700000000.0,
        plan=_plan(Operation.RESTART_SERVICE, FaultType.SERVICE_DOWN, "postgresql.service"),
        decision=_decision(
            Verdict.DEFER,
            [
                CheckResult(
                    check_name="verifier",
                    status=CheckStatus.UNKNOWN,
                    reason_code=ReasonCode.VERIFIER_ERROR,
                    detail="error",
                )
            ],
        ),
        outcome_key="DEFER",
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("DEFER").owner in res.text
    assert get_reason_wording(ReasonCode.VERIFIER_ERROR).owner in res.text


def test_not_run_states_nothing_ran_and_includes_guard_reason() -> None:
    record = IncidentRecord(
        incident_id="INC-0005",
        machine_id="m-001",
        fault_type=FaultType.CONFIG_ERROR,
        opened_at=1700000000.0,
        plan=_plan(Operation.ROLLBACK_CONFIG, FaultType.CONFIG_ERROR, "/sandbox/app/config"),
        decision=_decision(Verdict.APPROVE, []),
        outcome_key="not_run",
        guard_reason_code=ReasonCode.APPROVAL_TAMPERED,
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("not_run").owner in res.text
    assert get_reason_wording(ReasonCode.APPROVAL_TAMPERED).owner in res.text


def test_fixed_includes_before_and_after_disk_metrics() -> None:
    record = IncidentRecord(
        incident_id="INC-0006",
        machine_id="m-001",
        fault_type=FaultType.DISK_TEMP_FILES,
        opened_at=1700000000.0,
        closed_at=1700000060.0,
        plan=_plan(),
        decision=_decision(Verdict.APPROVE, []),
        outcome_key="fixed",
        before_sample=_sample(disk_pct=96.0),
        after_sample=_sample(ts=1700000060.0, disk_pct=72.0),
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("fixed").owner in res.text
    assert "96.0%" in res.text
    assert "72.0%" in res.text


def test_fix_failed_asks_owner_to_check_computer_for_restart() -> None:
    record = IncidentRecord(
        incident_id="INC-0007",
        machine_id="m-001",
        fault_type=FaultType.MEMORY_LEAK,
        opened_at=1700000000.0,
        closed_at=1700000060.0,
        plan=_plan(Operation.RESTART_APPLICATION, FaultType.MEMORY_LEAK, "shopapp.service"),
        decision=_decision(Verdict.APPROVE, []),
        outcome_key="fix_failed",
    )
    res = build_template_explanation(record)
    assert get_outcome_wording("fix_failed").owner in res.text
    assert "Please check this computer." in res.text
    assert res.urgent is False


@pytest.mark.parametrize(
    ("operation", "fault_type", "target"),
    [
        (Operation.CLEAR_TEMP, FaultType.DISK_TEMP_FILES, "/sandbox/app/tmp"),
        (Operation.ROTATE_LOGS, FaultType.DISK_LOGS, "/sandbox/app/logs"),
        (Operation.ROLLBACK_CONFIG, FaultType.CONFIG_ERROR, "/sandbox/app/config"),
    ],
)
def test_rolled_back_for_reversible_actions_includes_outcome_undo_and_follow_up(
    operation: Operation,
    fault_type: FaultType,
    target: str,
) -> None:
    record = IncidentRecord(
        incident_id="INC-0008",
        machine_id="m-001",
        fault_type=fault_type,
        opened_at=1700000000.0,
        closed_at=1700000060.0,
        plan=_plan(operation, fault_type, target),
        decision=_decision(Verdict.APPROVE, []),
        outcome_key="rolled_back",
        rolled_back=True,
        rollback_succeeded=True,
    )
    res = build_template_explanation(record)
    expected = (
        f"{get_outcome_wording('rolled_back').owner} "
        f"{get_undo_sentence(operation)} "
        f"{get_outcome_wording('rolled_back').follow_up}"
    )
    assert expected in res.text
    assert res.urgent is False


@pytest.mark.parametrize(
    ("operation", "fault_type", "target"),
    [
        (Operation.RESTART_APPLICATION, FaultType.MEMORY_LEAK, "shopapp.service"),
        (Operation.RESTART_SERVICE, FaultType.SERVICE_DOWN, "postgresql.service"),
    ],
)
def test_rolled_back_rejected_for_restart_actions(
    operation: Operation,
    fault_type: FaultType,
    target: str,
) -> None:
    with pytest.raises(ValidationError, match="rolled_back"):
        IncidentRecord(
            incident_id="INC-0008b",
            machine_id="m-001",
            fault_type=fault_type,
            opened_at=1700000000.0,
            plan=_plan(operation, fault_type, target),
            decision=_decision(Verdict.APPROVE, []),
            outcome_key="rolled_back",
            rolled_back=True,
            rollback_succeeded=True,
        )


def test_rolled_back_rejected_with_no_plan() -> None:
    with pytest.raises(ValidationError, match="rolled_back"):
        IncidentRecord(
            incident_id="INC-0008c",
            machine_id="m-001",
            fault_type=FaultType.DISK_TEMP_FILES,
            opened_at=1700000000.0,
            plan=None,
            decision=None,
            outcome_key="rolled_back",
            rolled_back=True,
            rollback_succeeded=True,
        )


def test_undo_failed_is_urgent() -> None:
    record = IncidentRecord(
        incident_id="INC-0009",
        machine_id="m-001",
        fault_type=FaultType.CONFIG_ERROR,
        opened_at=1700000000.0,
        closed_at=1700000060.0,
        plan=_plan(Operation.ROLLBACK_CONFIG, FaultType.CONFIG_ERROR, "/sandbox/app/config"),
        decision=_decision(Verdict.APPROVE, []),
        outcome_key="undo_failed",
        rolled_back=True,
        rollback_succeeded=False,
    )
    res = build_template_explanation(record)
    assert res.text.startswith("Urgent")
    assert get_outcome_wording("undo_failed").owner in res.text
    assert res.urgent is True


@pytest.mark.parametrize(
    ("operation", "fault_type", "target"),
    [
        (Operation.RESTART_APPLICATION, FaultType.MEMORY_LEAK, "shopapp.service"),
        (Operation.RESTART_SERVICE, FaultType.SERVICE_DOWN, "postgresql.service"),
    ],
)
def test_undo_failed_rejected_for_restart_actions(
    operation: Operation,
    fault_type: FaultType,
    target: str,
) -> None:
    with pytest.raises(ValidationError, match="undo_failed"):
        IncidentRecord(
            incident_id="INC-0009b",
            machine_id="m-001",
            fault_type=fault_type,
            opened_at=1700000000.0,
            plan=_plan(operation, fault_type, target),
            decision=_decision(Verdict.APPROVE, []),
            outcome_key="undo_failed",
            rolled_back=True,
            rollback_succeeded=False,
        )


def test_not_run_rejected_without_reason() -> None:
    with pytest.raises(ValidationError, match="not_run"):
        IncidentRecord(
            incident_id="INC-0005b",
            machine_id="m-001",
            fault_type=FaultType.CONFIG_ERROR,
            opened_at=1700000000.0,
            plan=_plan(Operation.ROLLBACK_CONFIG, FaultType.CONFIG_ERROR, "/sandbox/app/config"),
            decision=_decision(Verdict.APPROVE, []),
            outcome_key="not_run",
            guard_reason_code=None,
        )


def test_determinism_and_facts_hash_changes_with_facts() -> None:
    rec1 = IncidentRecord(
        incident_id="INC-0010",
        machine_id="m-001",
        fault_type=FaultType.DISK_TEMP_FILES,
        opened_at=1700000000.0,
        plan=_plan(),
        decision=_decision(Verdict.APPROVE, []),
        outcome_key="APPROVE",
    )
    rec2 = rec1.model_copy(update={"fault_type": FaultType.DISK_LOGS})
    r1a = build_template_explanation(rec1)
    r1b = build_template_explanation(rec1)
    r2 = build_template_explanation(rec2)
    assert r1a == r1b
    assert r1a.facts_hash != r2.facts_hash
