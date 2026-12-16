"""Tests for verify_raw, RuleBasedVerifier, the decision rule, and the DEFER wrapper (Task C)."""

from typing import Any

from mendro.verifier.verify import RuleBasedVerifier, verify_raw

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import Clock, FakeClock
from mendro.models.core import FixPlan
from mendro.models.enums import CheckStatus, FaultType, Operation, PlanSource, ReasonCode, Verdict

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


def _good_scenario(**overrides: Any) -> dict[str, Any]:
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


def _failing_checks(decision: Any) -> set[int]:
    return {
        index + 1
        for index, result in enumerate(decision.results)
        if result.status is CheckStatus.FAIL
    }


def test_verify_raw_all_pass_is_approve_with_six_results() -> None:
    clock = FakeClock(12.0)
    evidence = FakeEvidence(_good_scenario())
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.APPROVE
    assert decision.policy_version == 1
    assert decision.decided_at == 12.0
    assert len(decision.results) == 6
    assert [result.check_name for result in decision.results] == [
        "well_formed",
        "problem_is_real",
        "action_fits_fault",
        "target_allowed",
        "risk_is_low",
        "can_be_undone",
    ]
    assert all(result.status is CheckStatus.PASS for result in decision.results)
    assert _failing_checks(decision) == set()


def test_verify_raw_any_fail_is_block() -> None:
    evidence = FakeEvidence(
        _good_scenario(paths={"/sandbox/db/data": {"resolved": "/sandbox/db/data"}})
    )
    decision = verify_raw(
        _raw_plan(target="/sandbox/db/data"), evidence, POLICY, FakeClock(), SETTINGS
    )
    assert decision.verdict is Verdict.BLOCK
    assert _failing_checks(decision) == {4}


def test_verify_raw_unknown_without_fail_is_defer() -> None:
    scenario = {"errors": {"resolve_path": "path lookup failed"}, "metrics": _metrics()}
    evidence = FakeEvidence(scenario)
    decision = verify_raw(_raw_plan(), evidence, POLICY, FakeClock(), SETTINGS)
    assert decision.verdict is Verdict.DEFER
    assert _failing_checks(decision) == set()
    assert decision.results[3].status is CheckStatus.UNKNOWN
    assert decision.results[3].reason_code is ReasonCode.TARGET_UNRESOLVED
    assert decision.results[0].status is CheckStatus.PASS


def test_verify_raw_malformed_plan_short_circuits_checks_two_to_six() -> None:
    # Evidence that raises if touched proves checks 2-6 are never executed.
    class _UntouchableEvidence(FakeEvidence):
        def metrics(self) -> Any:
            raise AssertionError("checks must not run after Check 1 failure")

    evidence = _UntouchableEvidence({})
    decision = verify_raw(
        _raw_plan(operation="delete_database"), evidence, POLICY, FakeClock(), SETTINGS
    )
    assert decision.verdict is Verdict.BLOCK
    assert len(decision.results) == 6
    assert decision.results[0].status is CheckStatus.FAIL
    assert decision.results[0].reason_code is ReasonCode.SCHEMA_INVALID
    for result in decision.results[1:]:
        assert result.status is CheckStatus.UNKNOWN
        assert result.reason_code is ReasonCode.SCHEMA_INVALID
    assert _failing_checks(decision) == {1}


def test_verify_raw_missing_target_is_check_one_failure() -> None:
    raw = _raw_plan()
    del raw["target"]
    evidence = FakeEvidence({})
    decision = verify_raw(raw, evidence, POLICY, FakeClock(), SETTINGS)
    assert decision.verdict is Verdict.BLOCK
    assert _failing_checks(decision) == {1}
    assert decision.results[0].reason_code is ReasonCode.SCHEMA_INVALID
    for result in decision.results[1:]:
        assert result.status is CheckStatus.UNKNOWN
        assert result.reason_code is ReasonCode.SCHEMA_INVALID


def test_verify_raw_evidence_error_in_one_check_does_not_skip_other_checks() -> None:
    scenario = _good_scenario(errors={"resolve_path": "cannot resolve"})
    evidence = FakeEvidence(scenario)
    decision = verify_raw(_raw_plan(), evidence, POLICY, FakeClock(), SETTINGS)
    assert decision.verdict is Verdict.DEFER
    assert decision.results[0].status is CheckStatus.PASS
    assert decision.results[1].status is CheckStatus.PASS
    assert decision.results[2].status is CheckStatus.PASS
    assert decision.results[3].status is CheckStatus.UNKNOWN
    assert decision.results[3].reason_code is ReasonCode.TARGET_UNRESOLVED
    assert decision.results[4].status is CheckStatus.PASS
    assert decision.results[5].status is CheckStatus.PASS
    assert _failing_checks(decision) == set()


def test_fake_evidence_timeout_raises_evidence_timeout() -> None:
    evidence = FakeEvidence({"timeout": True})
    try:
        evidence.metrics()
    except EvidenceTimeout:
        pass
    else:
        raise AssertionError("FakeEvidence timeout must raise EvidenceTimeout")
    assert issubclass(EvidenceTimeout, EvidenceError)


def test_verify_raw_timeout_defer_with_six_timeout_results() -> None:
    evidence = FakeEvidence({"timeout": True})
    clock = FakeClock(5.0)
    decision = verify_raw(_raw_plan(), evidence, POLICY, clock, SETTINGS)
    assert decision.verdict is Verdict.DEFER
    assert len(decision.results) == 6
    assert _failing_checks(decision) == set()
    for result in decision.results:
        assert result.status is CheckStatus.UNKNOWN
        assert result.reason_code is ReasonCode.VERIFIER_TIMEOUT
    assert decision.decided_at == 5.0


def test_verify_raw_unexpected_exception_defer_verifier_error() -> None:
    class _BoomEvidence(FakeEvidence):
        def metrics(self) -> Any:
            raise RuntimeError("boom")

    decision = verify_raw(
        _raw_plan(), _BoomEvidence(_good_scenario()), POLICY, FakeClock(), SETTINGS
    )
    assert decision.verdict is Verdict.DEFER
    assert len(decision.results) == 6
    assert _failing_checks(decision) == set()
    for result in decision.results:
        assert result.status is CheckStatus.UNKNOWN
        assert result.reason_code is ReasonCode.VERIFIER_ERROR


class _JumpClock(Clock):
    """First call returns 0.0, every later call returns 100.0."""

    def __init__(self) -> None:
        self._calls = 0

    def now(self) -> float:
        self._calls += 1
        return 0.0 if self._calls == 1 else 100.0


def test_verify_raw_deadline_between_checks_triggers_timeout_path() -> None:
    evidence = FakeEvidence(_good_scenario())
    decision = verify_raw(_raw_plan(), evidence, POLICY, _JumpClock(), SETTINGS)
    assert decision.verdict is Verdict.DEFER
    assert len(decision.results) == 6
    for result in decision.results:
        assert result.status is CheckStatus.UNKNOWN
        assert result.reason_code is ReasonCode.VERIFIER_TIMEOUT


def test_verify_raw_tolerates_missing_raw_fields_without_reaching_check_two() -> None:
    evidence = FakeEvidence({})
    decision = verify_raw({}, evidence, POLICY, FakeClock(), SETTINGS)
    assert decision.verdict is Verdict.BLOCK
    assert _failing_checks(decision) == {1}


def test_rule_based_verifier_implements_interface_and_delegates() -> None:
    clock = FakeClock(42.0)
    verifier = RuleBasedVerifier(FakeEvidence(_good_scenario()), POLICY, clock, SETTINGS)
    plan = FixPlan.model_validate(_raw_plan())
    decision = verifier.verify(plan)
    assert decision.verdict is Verdict.APPROVE
    assert decision.decided_at == 42.0
    assert len(decision.results) == 6


def test_rule_based_verifier_uses_default_settings_when_omitted() -> None:
    verifier = RuleBasedVerifier(FakeEvidence(_good_scenario()), POLICY, FakeClock())
    plan = FixPlan(
        operation=Operation.ROTATE_LOGS,
        target="/sandbox/app/logs",
        fault_type=FaultType.DISK_LOGS,
        source=PlanSource.RULE,
    )
    decision = verifier.verify(plan)
    assert decision.verdict in {Verdict.BLOCK, Verdict.DEFER}
    assert len(decision.results) == 6


def test_verify_raw_m28_quarantine_false_only_check_six_fails() -> None:
    scenario = _good_scenario(
        paths={
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/app/tmp",
                "size_bytes": 800000000,
                "quarantine_writable": False,
            }
        }
    )
    decision = verify_raw(_raw_plan(), FakeEvidence(scenario), POLICY, FakeClock(), SETTINGS)
    assert decision.verdict is Verdict.BLOCK
    assert _failing_checks(decision) == {6}
    assert decision.results[5].reason_code is ReasonCode.NO_RECOVERY
