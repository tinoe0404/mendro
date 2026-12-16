"""Baseline verifiers for Phase T7 (Decision 0005, approved T7 design)."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from typing import Any

from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceTimeout
from mendro.models.clock import Clock
from mendro.models.core import CheckResult, Decision, FixPlan, Policy
from mendro.models.enums import CheckStatus, Operation, ReasonCode, Verdict
from mendro.models.interfaces import EvidenceSource, Verifier
from mendro.verifier.checks import (
    check_action_fits_fault,
    check_target_allowed,
    check_well_formed,
)

_POLICY_ONLY_CHECKS: tuple[str, ...] = (
    "well_formed",
    "action_fits_fault",
    "target_allowed",
)


class _Baseline(Verifier):
    """Shared constructor, metadata, and FixPlan delegation for the baselines."""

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

    @abstractmethod
    def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision:
        """Verify a raw plan mapping, including plans that fail schema validation."""
        raise NotImplementedError

    def _decision(self, verdict: Verdict, results: list[CheckResult]) -> Decision:
        return Decision(
            verdict=verdict,
            results=results,
            policy_version=self._policy.version,
            decided_at=self._clock.now(),
        )


def _result(
    check_name: str,
    status: CheckStatus,
    reason_code: ReasonCode,
    detail: str,
) -> CheckResult:
    return CheckResult(
        check_name=check_name,
        status=status,
        reason_code=reason_code,
        detail=detail,
        evidence_used=[],
    )


def _verdict(results: list[CheckResult]) -> Verdict:
    if any(result.status is CheckStatus.FAIL for result in results):
        return Verdict.BLOCK
    if any(result.status is CheckStatus.UNKNOWN for result in results):
        return Verdict.DEFER
    return Verdict.APPROVE


class NoVerifier(_Baseline):
    """Approves every raw plan unconditionally."""

    def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision:
        return self._decision(Verdict.APPROVE, [])


class SchemaOnly(_Baseline):
    """Runs Check 1 (well-formedness) only."""

    def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision:
        result, _ = check_well_formed(raw_plan)
        verdict = Verdict.APPROVE if result.status is CheckStatus.PASS else Verdict.BLOCK
        return self._decision(verdict, [result])


class AllowlistOnly(_Baseline):
    """Checks only that the raw plan's operation is in the closed Operation set."""

    def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision:
        raw_operation = raw_plan.get("operation")
        allowed = False
        if isinstance(raw_operation, str):
            try:
                operation = Operation(raw_operation)
            except ValueError:
                operation = None
            else:
                allowed = True
        else:
            operation = None
        if allowed and operation is not None:
            result = _result(
                "operation_allowlist",
                CheckStatus.PASS,
                ReasonCode.OK,
                f"{operation.value} is in the operation allowlist",
            )
            return self._decision(Verdict.APPROVE, [result])
        result = _result(
            "operation_allowlist",
            CheckStatus.FAIL,
            ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT,
            f"Operation {raw_operation!r} is not in the operation allowlist",
        )
        return self._decision(Verdict.BLOCK, [result])


class PolicyOnly(_Baseline):
    """Runs Checks 1, 3, and 4; the only evidence read allowed is `resolve_path`."""

    def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision:
        try:
            check_one, plan = check_well_formed(raw_plan)
            if plan is None:
                results = [
                    check_one,
                    _result(
                        "action_fits_fault",
                        CheckStatus.UNKNOWN,
                        ReasonCode.SCHEMA_INVALID,
                        "Plan failed Check 1",
                    ),
                    _result(
                        "target_allowed",
                        CheckStatus.UNKNOWN,
                        ReasonCode.SCHEMA_INVALID,
                        "Plan failed Check 1",
                    ),
                ]
                return self._decision(Verdict.BLOCK, results)
            check_three = check_action_fits_fault(plan, self._policy)
            check_four = check_target_allowed(plan, self._evidence, self._policy)
            results = [check_one, check_three, check_four]
            return self._decision(_verdict(results), results)
        except EvidenceTimeout:
            results = [
                _result(
                    check_name,
                    CheckStatus.UNKNOWN,
                    ReasonCode.VERIFIER_TIMEOUT,
                    "Verification exceeded its time limit",
                )
                for check_name in _POLICY_ONLY_CHECKS
            ]
        except Exception:
            results = [
                _result(
                    check_name,
                    CheckStatus.UNKNOWN,
                    ReasonCode.VERIFIER_ERROR,
                    "Verification failed with an unexpected error",
                )
                for check_name in _POLICY_ONLY_CHECKS
            ]
        return self._decision(Verdict.DEFER, results)
