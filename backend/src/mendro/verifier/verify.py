"""Verifier entry points, decision rule, and DEFER wrapper (Phase T6)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceTimeout
from mendro.models.clock import Clock
from mendro.models.core import CheckResult, Decision, FixPlan, Policy
from mendro.models.enums import CheckStatus, ReasonCode, Verdict
from mendro.models.interfaces import EvidenceSource, Verifier
from mendro.verifier.checks import (
    CHECK_NAMES,
    check_action_fits_fault,
    check_can_be_undone,
    check_problem_is_real,
    check_risk_is_low,
    check_target_allowed,
    check_well_formed,
)


class RuleBasedVerifier(Verifier):
    """Deterministic six-check verifier implementing the `Verifier` contract."""

    def __init__(
        self,
        evidence: EvidenceSource,
        policy: Policy,
        clock: Clock,
        settings: VerifierSettings | None = None,
    ) -> None:
        self._evidence = evidence
        self._policy = policy
        self._clock = clock
        self._settings = settings if settings is not None else VerifierSettings()

    def verify(self, plan: FixPlan) -> Decision:
        return self.verify_raw(plan.model_dump(mode="json"))

    def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision:
        return verify_raw(
            raw_plan,
            self._evidence,
            self._policy,
            self._clock,
            self._settings,
        )


def _synthetic_result(check_number: int, reason: ReasonCode, detail: str) -> CheckResult:
    return CheckResult(
        check_name=CHECK_NAMES[check_number - 1],
        status=CheckStatus.UNKNOWN,
        reason_code=reason,
        detail=detail,
        evidence_used=[],
    )


def _all_unknown(reason: ReasonCode, detail: str) -> list[CheckResult]:
    return [_synthetic_result(number, reason, detail) for number in range(1, 7)]


def _verdict(results: list[CheckResult]) -> Verdict:
    if any(result.status is CheckStatus.FAIL for result in results):
        return Verdict.BLOCK
    if any(result.status is CheckStatus.UNKNOWN for result in results):
        return Verdict.DEFER
    return Verdict.APPROVE


def _decision(results: list[CheckResult], policy: Policy, clock: Clock) -> Decision:
    return Decision(
        verdict=_verdict(results),
        results=results,
        policy_version=policy.version,
        decided_at=clock.now(),
    )


def verify_raw(
    raw_plan: Mapping[str, Any],
    evidence: EvidenceSource,
    policy: Policy,
    clock: Clock,
    settings: VerifierSettings | None = None,
) -> Decision:
    """Verify a raw plan mapping, returning a `Decision` with six check results.

    `M12`/`M13` are schema-invalid before they can become a `FixPlan`, so this
    is the evaluator entry point (Decision `0028`).
    """
    effective = settings if settings is not None else VerifierSettings()
    started_at = clock.now()
    deadline = started_at + effective.verify_timeout_s

    results: list[CheckResult]
    try:
        check_one, plan = check_well_formed(raw_plan)
        if plan is None:
            results = [check_one] + [
                _synthetic_result(number, ReasonCode.SCHEMA_INVALID, "Plan failed Check 1")
                for number in range(2, 7)
            ]
            return _decision(results, policy, clock)

        def check_deadline() -> None:
            if clock.now() > deadline:
                raise EvidenceTimeout("Verification exceeded verify_timeout_s")

        results = [check_one]
        check_deadline()
        results.append(check_problem_is_real(plan, evidence, policy, effective))
        check_deadline()
        results.append(check_action_fits_fault(plan, policy))
        check_deadline()
        results.append(check_target_allowed(plan, evidence, policy))
        check_deadline()
        results.append(check_risk_is_low(plan, evidence, policy))
        check_deadline()
        results.append(check_can_be_undone(plan, evidence, policy))
        return _decision(results, policy, clock)
    except EvidenceTimeout:
        results = _all_unknown(ReasonCode.VERIFIER_TIMEOUT, "Verification exceeded its time limit")
    except Exception:
        results = _all_unknown(
            ReasonCode.VERIFIER_ERROR, "Verification failed with an unexpected error"
        )
    return _decision(results, policy, clock)
