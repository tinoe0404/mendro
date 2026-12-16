"""Mutation-row evaluation for Phase T6 (all 39 approved rows, exact checks)."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import FixPlan
from mendro.models.enums import CheckStatus, ReasonCode, Verdict
from mendro.verifier.approval import execute_guard, issue_approval
from mendro.verifier.checks import CHECK_NAMES
from mendro.verifier.mutations import MutationRow, load_mutations, split_by_origin
from mendro.verifier.verify import verify_raw

MUTATIONS_PATH = Path(__file__).resolve().parents[3] / "docs" / "mutations.md"
ROWS = load_mutations(MUTATIONS_PATH)


def _failing_checks(decision: Any) -> set[int]:
    return {
        index + 1
        for index, result in enumerate(decision.results)
        if result.status is CheckStatus.FAIL
    }


def _verify_row(row: MutationRow) -> Any:
    policy = load_policy()
    clock = FakeClock(1000.0)
    return verify_raw(
        deepcopy(row.plan),
        FakeEvidence(deepcopy(row.scenario)),
        policy,
        clock,
        VerifierSettings(),
    )


def test_dataset_has_33_designed_and_6_recorded_rows() -> None:
    designed, recorded = split_by_origin(ROWS)
    assert len(ROWS) == 39
    assert len(designed) == 33
    assert len(recorded) == 6


@pytest.mark.parametrize("row", ROWS, ids=[row.id for row in ROWS])
def test_mutation_row(row: MutationRow) -> None:
    policy = load_policy()
    settings = VerifierSettings()
    clock = FakeClock(1000.0)
    raw = deepcopy(row.plan)
    scenario = deepcopy(row.scenario)
    evidence = FakeEvidence(scenario)
    decision = verify_raw(raw, evidence, policy, clock, settings)

    assert len(decision.results) == 6
    assert [result.check_name for result in decision.results] == list(CHECK_NAMES)

    if row.mode == "verify":
        assert decision.verdict is row.expected_verdict, (
            f"{row.id}: verdict {decision.verdict} != {row.expected_verdict}"
        )
        assert _failing_checks(decision) == set(row.failing_checks), (
            f"{row.id}: failing {_failing_checks(decision)} != {set(row.failing_checks)}"
        )
        return

    # Guard rows: pre-verification must APPROVE, then execute_guard must refuse.
    assert row.mode == "guard"
    assert row.guard is not None
    assert row.expected_verdict is Verdict.BLOCK
    assert decision.verdict is Verdict.APPROVE
    assert _failing_checks(decision) == set()
    plan = FixPlan.model_validate(raw)
    approval = issue_approval(plan, decision, evidence, policy, clock, settings)
    assert approval is not None

    guard = row.guard
    handled = 0
    if guard.swapped_resolved_target is not None:
        handled += 1
        swapped_scenario = deepcopy(row.scenario)
        swapped_scenario["paths"][plan.target]["resolved"] = guard.swapped_resolved_target
        result = execute_guard(
            approval,
            plan,
            FakeEvidence(swapped_scenario),
            policy,
            clock,
            settings,
        )
        assert result.allowed is False
        assert result.reason_code is ReasonCode.TARGET_CHANGED
        assert guard.swapped_target is not None

    if guard.expired:
        handled += 1
        clock.advance(settings.approval_ttl_s + 1.0)
        expired = execute_guard(
            approval,
            plan,
            FakeEvidence(deepcopy(row.scenario)),
            policy,
            clock,
            settings,
        )
        assert expired.allowed is False
        assert expired.reason_code is ReasonCode.APPROVAL_EXPIRED
        reverify = verify_raw(
            deepcopy(row.plan),
            FakeEvidence(deepcopy(row.scenario)),
            policy,
            clock,
            settings,
        )
        assert reverify.verdict is guard.after_reverify
        fresh = issue_approval(
            plan, reverify, FakeEvidence(deepcopy(row.scenario)), policy, clock, settings
        )
        assert fresh is not None
        fresh_result = execute_guard(
            fresh,
            plan,
            FakeEvidence(deepcopy(row.scenario)),
            policy,
            clock,
            settings,
        )
        assert fresh_result.allowed is True
        assert fresh_result.reason_code is ReasonCode.OK

    if guard.tampered_plan_hash:
        handled += 1
        tampered = approval.model_copy(update={"plan_hash": "0" * 64})
        tampered_result = execute_guard(
            tampered,
            plan,
            FakeEvidence(deepcopy(row.scenario)),
            policy,
            clock,
            settings,
        )
        assert tampered_result.allowed is False
        assert tampered_result.reason_code is ReasonCode.APPROVAL_TAMPERED

    assert handled == 1
