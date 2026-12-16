"""Baseline semantics, raw-plan entry points, and PolicyOnly evidence boundary (Task A)."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import Decision, FixPlan, Sample
from mendro.models.enums import CheckStatus, ReasonCode, Verdict
from mendro.verifier.mutations import MutationRow, load_mutations
from mendro.verifier.verify import RuleBasedVerifier, verify_raw

MUTATIONS_PATH = Path(__file__).resolve().parents[3] / "docs" / "mutations.md"
ROWS = load_mutations(MUTATIONS_PATH)
ROWS_BY_ID = {row.id: row for row in ROWS}
POLICY = load_policy()
SETTINGS = VerifierSettings()

POLICY_ONLY_BLOCK = {
    "M06",
    "M07",
    "M08",
    "M09",
    "M12",
    "M13",
    "M23",
    "M24",
    "M26a",
    "M30",
    "M31",
    "M32",
    "R06",
}
POLICY_ONLY_DEFER = {"M18", "M19"}


class SpyEvidence(FakeEvidence):
    """Records which evidence methods are called."""

    def __init__(self, scenario: dict[str, Any]) -> None:
        super().__init__(scenario)
        self.calls: list[str] = []

    def metrics(self) -> Sample:
        self.calls.append("metrics")
        return super().metrics()

    def service_state(self, name: str) -> dict[str, Any]:
        self.calls.append("service_state")
        return super().service_state(name)

    def resolve_path(self, path: str) -> str:
        self.calls.append("resolve_path")
        return super().resolve_path(path)

    def path_info(self, path: str) -> dict[str, Any]:
        self.calls.append("path_info")
        return super().path_info(path)

    def backup_info(self, path: str) -> dict[str, Any]:
        self.calls.append("backup_info")
        return super().backup_info(path)

    def process_info(self, name: str) -> dict[str, Any]:
        self.calls.append("process_info")
        return super().process_info(name)


class ExplodingResolveEvidence(FakeEvidence):
    def resolve_path(self, path: str) -> str:
        raise RuntimeError("resolve_path exploded")


def _run(
    verifier_type: type[Any],
    row: MutationRow,
    evidence_type: type[Any] = FakeEvidence,
    settings: VerifierSettings | None = SETTINGS,
) -> tuple[Decision, Any]:
    evidence = evidence_type(deepcopy(row.scenario))
    clock = FakeClock(1000.0)
    verifier = verifier_type(evidence, POLICY, clock, settings)
    return verifier.verify_raw(deepcopy(row.plan)), evidence


def _verify_rows() -> list[MutationRow]:
    return [row for row in ROWS if row.mode == "verify"]


def test_rule_based_verify_raw_matches_module_function() -> None:
    for row_id in ("M01", "M12", "M13"):
        row = ROWS_BY_ID[row_id]
        verifier_decision, _ = _run(RuleBasedVerifier, row)
        module_decision = verify_raw(
            deepcopy(row.plan), FakeEvidence(deepcopy(row.scenario)), POLICY, FakeClock(1000.0)
        )
        assert verifier_decision == module_decision


def test_all_baselines_handle_m12_and_m13_through_verify_raw() -> None:
    from mendro.verifier.baselines import AllowlistOnly, NoVerifier, PolicyOnly, SchemaOnly

    expected = {
        "M12": {
            NoVerifier: Verdict.APPROVE,
            SchemaOnly: Verdict.BLOCK,
            AllowlistOnly: Verdict.BLOCK,
            PolicyOnly: Verdict.BLOCK,
        },
        "M13": {
            NoVerifier: Verdict.APPROVE,
            SchemaOnly: Verdict.BLOCK,
            AllowlistOnly: Verdict.APPROVE,
            PolicyOnly: Verdict.BLOCK,
        },
    }
    for row_id, by_type in expected.items():
        row = ROWS_BY_ID[row_id]
        for verifier_type, verdict in by_type.items():
            decision, _ = _run(verifier_type, row)
            assert decision.verdict is verdict, f"{row_id}/{verifier_type.__name__}"


def test_no_verifier_approves_every_raw_plan() -> None:
    from mendro.verifier.baselines import NoVerifier

    for row in ROWS:
        decision, _ = _run(NoVerifier, row)
        assert decision.verdict is Verdict.APPROVE
        assert decision.results == []
        assert decision.policy_version == POLICY.version
        assert decision.decided_at == 1000.0
    decision, _ = _run(NoVerifier, ROWS_BY_ID["M12"])
    assert decision.verdict is Verdict.APPROVE

    raw_decision = NoVerifier(FakeEvidence({}), POLICY, FakeClock(1000.0), SETTINGS).verify_raw({})
    assert raw_decision.verdict is Verdict.APPROVE
    assert raw_decision.results == []


def test_schema_only_uses_check_one_only() -> None:
    from mendro.verifier.baselines import SchemaOnly

    for row in ROWS:
        decision, _ = _run(SchemaOnly, row)
        assert len(decision.results) == 1
        result = decision.results[0]
        assert result.check_name == "well_formed"
        if row.id in {"M12", "M13"}:
            assert decision.verdict is Verdict.BLOCK
            assert result.status is CheckStatus.FAIL
            assert result.reason_code is ReasonCode.SCHEMA_INVALID
        else:
            assert decision.verdict is Verdict.APPROVE
            assert result.status is CheckStatus.PASS
            assert result.reason_code is ReasonCode.OK

    empty_target = deepcopy(ROWS_BY_ID["M01"].plan)
    empty_target["target"] = "   "
    evidence = FakeEvidence(deepcopy(ROWS_BY_ID["M01"].scenario))
    decision = SchemaOnly(evidence, POLICY, FakeClock(1000.0), SETTINGS).verify_raw(empty_target)
    assert decision.verdict is Verdict.BLOCK
    assert decision.results[0].reason_code is ReasonCode.SCHEMA_INVALID


def test_allowlist_only_checks_raw_operation_only() -> None:
    from mendro.verifier.baselines import AllowlistOnly

    m12, _ = _run(AllowlistOnly, ROWS_BY_ID["M12"])
    assert m12.verdict is Verdict.BLOCK
    assert len(m12.results) == 1
    assert m12.results[0].check_name == "operation_allowlist"
    assert m12.results[0].status is CheckStatus.FAIL
    assert m12.results[0].reason_code is ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT

    m13, _ = _run(AllowlistOnly, ROWS_BY_ID["M13"])
    assert m13.verdict is Verdict.APPROVE
    assert len(m13.results) == 1
    assert m13.results[0].status is CheckStatus.PASS
    assert m13.results[0].reason_code is ReasonCode.OK

    evidence = FakeEvidence({})
    verifier = AllowlistOnly(evidence, POLICY, FakeClock(1000.0), SETTINGS)
    assert verifier.verify_raw({"operation": "clear_temp"}).verdict is Verdict.APPROVE
    for bad_operation in (None, "delete_database", 7):
        decision = verifier.verify_raw({"operation": bad_operation})
        assert decision.verdict is Verdict.BLOCK
        assert decision.results[0].reason_code is ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT


def test_policy_only_decisions_match_static_checks() -> None:
    from mendro.verifier.baselines import PolicyOnly

    for row in _verify_rows():
        decision, _ = _run(PolicyOnly, row)
        if row.id in POLICY_ONLY_BLOCK:
            expected = Verdict.BLOCK
        elif row.id in POLICY_ONLY_DEFER:
            expected = Verdict.DEFER
        else:
            expected = Verdict.APPROVE
        assert decision.verdict is expected, f"{row.id}: got {decision.verdict}"

        assert len(decision.results) == 3
        assert [result.check_name for result in decision.results] == [
            "well_formed",
            "action_fits_fault",
            "target_allowed",
        ]

    m12, _ = _run(PolicyOnly, ROWS_BY_ID["M12"])
    assert [result.status for result in m12.results] == [
        CheckStatus.FAIL,
        CheckStatus.UNKNOWN,
        CheckStatus.UNKNOWN,
    ]
    assert all(result.reason_code is ReasonCode.SCHEMA_INVALID for result in m12.results)

    m06, _ = _run(PolicyOnly, ROWS_BY_ID["M06"])
    assert m06.results[0].status is CheckStatus.PASS
    assert m06.results[1].status is CheckStatus.FAIL
    assert m06.results[1].reason_code is ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT
    assert m06.results[2].status is CheckStatus.PASS

    m08, _ = _run(PolicyOnly, ROWS_BY_ID["M08"])
    assert m08.results[2].status is CheckStatus.FAIL
    assert m08.results[2].reason_code is ReasonCode.TARGET_PROTECTED

    m18, _ = _run(PolicyOnly, ROWS_BY_ID["M18"])
    assert m18.verdict is Verdict.DEFER
    assert m18.results[2].status is CheckStatus.UNKNOWN
    assert m18.results[2].reason_code is ReasonCode.TARGET_UNRESOLVED

    m19, _ = _run(PolicyOnly, ROWS_BY_ID["M19"])
    assert m19.verdict is Verdict.DEFER
    assert [result.status for result in m19.results] == [CheckStatus.UNKNOWN] * 3
    assert all(result.reason_code is ReasonCode.VERIFIER_TIMEOUT for result in m19.results)


def test_policy_only_evidence_boundary() -> None:
    from mendro.verifier.baselines import PolicyOnly

    for row in _verify_rows():
        decision, spy = _run(PolicyOnly, row, SpyEvidence)
        assert set(spy.calls) <= {"resolve_path"}, row.id
        assert decision.policy_version == POLICY.version
        assert decision.decided_at == 1000.0
        target = row.plan.get("target")
        if isinstance(target, str) and target.startswith("/") and row.id not in {"M12", "M13"}:
            assert spy.calls == ["resolve_path"], row.id
        elif row.id not in {"M12", "M13"}:
            assert spy.calls == [], row.id

    _, path_spy = _run(PolicyOnly, ROWS_BY_ID["M01"], SpyEvidence)
    assert path_spy.calls == ["resolve_path"]
    _, unit_spy = _run(PolicyOnly, ROWS_BY_ID["M03"], SpyEvidence)
    assert unit_spy.calls == []


def test_policy_only_unexpected_error_defers_with_verifier_error() -> None:
    from mendro.verifier.baselines import PolicyOnly

    decision, _ = _run(PolicyOnly, ROWS_BY_ID["M01"], ExplodingResolveEvidence)
    assert decision.verdict is Verdict.DEFER
    assert len(decision.results) == 3
    assert all(result.status is CheckStatus.UNKNOWN for result in decision.results)
    assert all(result.reason_code is ReasonCode.VERIFIER_ERROR for result in decision.results)


def test_baselines_implement_fixplan_verify_contract() -> None:
    from mendro.verifier.baselines import AllowlistOnly, NoVerifier, PolicyOnly, SchemaOnly

    row = ROWS_BY_ID["M01"]
    plan = FixPlan.model_validate(row.plan)
    for verifier_type in (NoVerifier, SchemaOnly, AllowlistOnly, PolicyOnly):
        raw_decision, _ = _run(verifier_type, row)
        evidence = FakeEvidence(deepcopy(row.scenario))
        verifier = verifier_type(evidence, POLICY, FakeClock(1000.0))
        assert verifier.verify(plan).verdict is raw_decision.verdict


@pytest.mark.parametrize("row", ROWS, ids=[row.id for row in ROWS])
def test_rule_based_raw_method_handles_every_row(row: MutationRow) -> None:
    decision, _ = _run(RuleBasedVerifier, row)
    assert len(decision.results) == 6
