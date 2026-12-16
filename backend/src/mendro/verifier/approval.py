"""Approval record, plan hashing, and the pre-execution guard (Phase T6)."""

from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict

from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceError
from mendro.models.clock import Clock
from mendro.models.core import Approval, Decision, FixPlan, Policy
from mendro.models.enums import CheckStatus, ReasonCode, Verdict
from mendro.models.interfaces import EvidenceSource
from mendro.verifier.verify import verify_raw


class GuardResult(BaseModel):
    """Result of `execute_guard`: allow/refuse plus the audit reason."""

    model_config = ConfigDict(frozen=True)

    allowed: bool
    reason_code: ReasonCode
    detail: str


def plan_hash(plan: FixPlan) -> str:
    """Return the SHA-256 hex digest of the canonical JSON plan."""
    payload = json.dumps(plan.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _current_target(plan: FixPlan, evidence: EvidenceSource) -> str | None:
    target = plan.target.strip()
    if not target.startswith("/"):
        return target
    try:
        resolved = evidence.resolve_path(target)
    except EvidenceError:
        return None
    if not isinstance(resolved, str) or not resolved.startswith("/"):
        return None
    return resolved


def issue_approval(
    plan: FixPlan,
    decision: Decision,
    evidence: EvidenceSource,
    policy: Policy,
    clock: Clock,
    settings: VerifierSettings | None = None,
) -> Approval | None:
    """Issue an approval only for an APPROVE decision (Decision `0028`)."""
    if decision.verdict is not Verdict.APPROVE:
        return None
    effective = settings if settings is not None else VerifierSettings()
    resolved_target = _current_target(plan, evidence)
    if resolved_target is None:
        return None
    return Approval(
        plan_hash=plan_hash(plan),
        resolved_target=resolved_target,
        policy_version=policy.version,
        expires_at=clock.now() + effective.approval_ttl_s,
    )


def _refuse(reason_code: ReasonCode, detail: str) -> GuardResult:
    return GuardResult(allowed=False, reason_code=reason_code, detail=detail)


def execute_guard(
    approval: Approval,
    plan: FixPlan,
    evidence: EvidenceSource,
    policy: Policy,
    clock: Clock,
    settings: VerifierSettings | None = None,
) -> GuardResult:
    """Pre-execution guard: tamper, expiry, target change, then re-verify."""
    effective = settings if settings is not None else VerifierSettings()

    if approval.plan_hash != plan_hash(plan):
        return _refuse(ReasonCode.APPROVAL_TAMPERED, "Plan hash does not match the approval")

    if approval.policy_version != policy.version:
        return _refuse(
            ReasonCode.APPROVAL_TAMPERED,
            "Policy version changed since the approval was issued",
        )

    if clock.now() > approval.expires_at:
        return _refuse(ReasonCode.APPROVAL_EXPIRED, "Approval has expired")

    current_target = _current_target(plan, evidence)
    if current_target is None or current_target != approval.resolved_target:
        return _refuse(
            ReasonCode.TARGET_CHANGED,
            f"Approved target {approval.resolved_target!r} is now {current_target!r}",
        )

    decision = verify_raw(plan.model_dump(mode="json"), evidence, policy, clock, effective)
    if decision.verdict is Verdict.APPROVE:
        return GuardResult(
            allowed=True,
            reason_code=ReasonCode.OK,
            detail="Approval is valid and the plan re-verifies",
        )

    target_status = CheckStatus.FAIL if decision.verdict is Verdict.BLOCK else CheckStatus.UNKNOWN
    reason_code = ReasonCode.VERIFIER_ERROR
    for result in decision.results:
        if result.status is target_status:
            reason_code = result.reason_code
            break
    return _refuse(reason_code, f"Re-verification returned {decision.verdict.value}")
