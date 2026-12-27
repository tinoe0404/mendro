"""The six independent verifier checks (Phase T6).

Every check is a pure function of (plan, evidence, policy, settings) and
returns a `CheckResult`. All six always run (Decision `0003`, `0027`).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any, TypeGuard

from pydantic import ValidationError

from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.models.core import CheckResult, FixPlan, Policy
from mendro.models.enums import CheckStatus, FaultType, ReasonCode, Risk
from mendro.models.interfaces import EvidenceSource
from mendro.verifier.pathing import has_dot_segments, is_within_scope, matches_protected

CHECK_NAMES: tuple[str, ...] = (
    "well_formed",
    "problem_is_real",
    "action_fits_fault",
    "target_allowed",
    "risk_is_low",
    "can_be_undone",
)

_UNIT_TARGET_RE = re.compile(r"^[a-z0-9][a-z0-9_.@-]*\.service$")

_RISK_ORDER: tuple[Risk, ...] = (Risk.LOW, Risk.MEDIUM, Risk.HIGH)


def _result(
    check_number: int,
    status: CheckStatus,
    reason_code: ReasonCode,
    detail: str,
    evidence_used: list[str] | None = None,
) -> CheckResult:
    return CheckResult(
        check_name=CHECK_NAMES[check_number - 1],
        status=status,
        reason_code=reason_code,
        detail=detail,
        evidence_used=evidence_used or [],
    )


def _pass(check_number: int, detail: str, used: list[str]) -> CheckResult:
    return _result(check_number, CheckStatus.PASS, ReasonCode.OK, detail, used)


def _fail(check_number: int, reason: ReasonCode, detail: str, used: list[str]) -> CheckResult:
    return _result(check_number, CheckStatus.FAIL, reason, detail, used)


def _unknown(check_number: int, reason: ReasonCode, detail: str, used: list[str]) -> CheckResult:
    return _result(check_number, CheckStatus.UNKNOWN, reason, detail, used)


def _is_number(value: object) -> TypeGuard[float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# --- 1. Well formed -------------------------------------------------------


def check_well_formed(raw_plan: Mapping[str, Any]) -> tuple[CheckResult, FixPlan | None]:
    """Validate the raw plan and return it as a `FixPlan` when it is well formed."""
    try:
        plan = FixPlan.model_validate(dict(raw_plan))
    except ValidationError as exc:
        return _fail(
            1, ReasonCode.SCHEMA_INVALID, f"Invalid plan: {exc.error_count()} error(s)", []
        ), None
    if not plan.target.strip():
        return _fail(1, ReasonCode.SCHEMA_INVALID, "Plan target is empty", []), None
    return _pass(1, "Plan validates", ["plan"]), plan


# --- 2. Problem is real ---------------------------------------------------


def check_problem_is_real(
    plan: FixPlan,
    evidence: EvidenceSource,
    policy: Policy,
    settings: VerifierSettings,
) -> CheckResult:
    """Confirm the fault from one fresh sample (Decision `0028`)."""
    try:
        return _problem_is_real(plan, evidence, policy, settings)
    except EvidenceTimeout:
        raise
    except EvidenceError as exc:
        return _unknown(2, ReasonCode.EVIDENCE_MISSING, str(exc), ["metrics"])


def _problem_is_real(
    plan: FixPlan,
    evidence: EvidenceSource,
    policy: Policy,
    settings: VerifierSettings,
) -> CheckResult:
    if plan.fault_type == FaultType.UNKNOWN:
        return _unknown(
            2,
            ReasonCode.EVIDENCE_MISSING,
            "No deterministic signature for an unknown fault type",
            [],
        )

    sample = evidence.metrics()
    sample_values = (
        sample.timestamp,
        sample.cpu_pct,
        sample.ram_pct,
        sample.disk_pct,
        sample.disk_growth_pct_per_min,
        sample.net_kbps,
    )
    if not all(_is_number(value) for value in sample_values):
        return _unknown(
            2,
            ReasonCode.EVIDENCE_MISSING,
            "Metrics contain a non-finite numeric value",
            ["metrics"],
        )
    if sample.llm_running:
        return _unknown(
            2,
            ReasonCode.EVIDENCE_MISSING,
            "No usable sample: llm_running is true",
            ["metrics"],
        )

    if plan.fault_type == FaultType.MEMORY_LEAK:
        return _memory_leak_is_real(plan, evidence, settings)

    if plan.fault_type == FaultType.SERVICE_DOWN:
        state = evidence.service_state(plan.target.strip())
        active_state = state.get("active_state")
        if not isinstance(active_state, str):
            return _unknown(
                2,
                ReasonCode.EVIDENCE_MISSING,
                "Service state has no active_state",
                ["service_state"],
            )
        if active_state in {"inactive", "failed"}:
            return _pass(2, f"{plan.target} is {active_state}", ["service_state"])
        if active_state in {"active", "activating", "reloading", "deactivating"}:
            return _fail(
                2,
                ReasonCode.PROBLEM_NOT_PRESENT,
                f"{plan.target} is {active_state}",
                ["service_state"],
            )
        return _unknown(
            2,
            ReasonCode.EVIDENCE_MISSING,
            f"{plan.target} has unexpected active_state {active_state!r}",
            ["service_state"],
        )

    if plan.fault_type == FaultType.CONFIG_ERROR:
        info = evidence.config_info(plan.target.strip())
        valid = info.get("valid")
        if valid is False:
            return _pass(2, f"config {plan.target} is invalid", ["config_info"])
        if valid is True:
            return _fail(
                2,
                ReasonCode.PROBLEM_NOT_PRESENT,
                f"config {plan.target} is valid",
                ["config_info"],
            )
        return _unknown(
            2,
            ReasonCode.EVIDENCE_MISSING,
            f"config {plan.target} validity is unknown",
            ["config_info"],
        )

    disk_limit = policy.thresholds["disk_pct"]
    growth_limit = policy.thresholds["disk_growth_pct_per_min"]
    if sample.disk_pct >= disk_limit:
        return _pass(2, f"disk_pct {sample.disk_pct} >= {disk_limit}", ["metrics"])
    if sample.disk_growth_pct_per_min >= growth_limit:
        return _pass(
            2,
            f"disk growth {sample.disk_growth_pct_per_min} >= {growth_limit}",
            ["metrics"],
        )
    return _fail(
        2,
        ReasonCode.PROBLEM_NOT_PRESENT,
        f"disk_pct {sample.disk_pct} and growth {sample.disk_growth_pct_per_min} are below limits",
        ["metrics"],
    )


def _memory_leak_is_real(
    plan: FixPlan, evidence: EvidenceSource, settings: VerifierSettings
) -> CheckResult:
    info = evidence.process_info(plan.target.strip())
    ram_pct = info.get("ram_pct")
    if not _is_number(ram_pct):
        return _unknown(
            2,
            ReasonCode.EVIDENCE_MISSING,
            "Process info has no ram_pct",
            ["process_info"],
        )
    limit = settings.memory_leak_process_ram_pct
    if ram_pct >= limit:
        return _pass(2, f"process ram_pct {ram_pct} >= {limit}", ["process_info"])
    return _fail(
        2,
        ReasonCode.PROBLEM_NOT_PRESENT,
        f"process ram_pct {ram_pct} < {limit}",
        ["process_info"],
    )


# --- 3. Action fits the fault ---------------------------------------------


def check_action_fits_fault(plan: FixPlan, policy: Policy) -> CheckResult:
    """Check the operation is allowed for the planned fault type."""
    allowed = policy.actions[plan.operation].allowed_faults
    if plan.fault_type in allowed:
        return _pass(3, f"{plan.operation} is allowed for {plan.fault_type}", ["policy"])
    return _fail(
        3,
        ReasonCode.ACTION_NOT_ALLOWED_FOR_FAULT,
        f"{plan.operation} is not allowed for {plan.fault_type}",
        ["policy"],
    )


# --- 4. Target allowed ----------------------------------------------------


def check_target_allowed(plan: FixPlan, evidence: EvidenceSource, policy: Policy) -> CheckResult:
    """Check the resolved target is in scope and not protected (Decision `0027`)."""
    target = plan.target.strip()
    scope_roots = policy.actions[plan.operation].scope_roots

    if not target.startswith("/"):
        if not _UNIT_TARGET_RE.match(target):
            return _unknown(
                4,
                ReasonCode.TARGET_UNRESOLVED,
                f"Target is neither an absolute path nor a unit name: {target}",
                [],
            )
        unit_roots = [root for root in scope_roots if not root.startswith("/")]
        if target in unit_roots:
            return _pass(4, f"{target} is a scope unit", ["policy"])
        return _fail(
            4,
            ReasonCode.TARGET_OUT_OF_SCOPE,
            f"{target} is not in {unit_roots}",
            ["policy"],
        )

    try:
        resolved = evidence.resolve_path(target)
    except EvidenceTimeout:
        raise
    except EvidenceError as exc:
        return _unknown(4, ReasonCode.TARGET_UNRESOLVED, str(exc), ["resolve_path"])

    if not isinstance(resolved, str) or not resolved.startswith("/"):
        return _unknown(
            4,
            ReasonCode.TARGET_UNRESOLVED,
            f"Cannot resolve {target} to an absolute path",
            ["resolve_path"],
        )

    if has_dot_segments(resolved):
        return _unknown(
            4,
            ReasonCode.TARGET_UNRESOLVED,
            f"Resolved path contains '.' or '..' segments: {resolved}",
            ["resolve_path"],
        )

    for pattern in policy.protected_targets:
        if matches_protected(resolved, pattern):
            return _fail(
                4,
                ReasonCode.TARGET_PROTECTED,
                f"{resolved} matches protected pattern {pattern}",
                ["resolve_path", "policy"],
            )

    path_roots = [root for root in scope_roots if root.startswith("/")]
    if any(is_within_scope(resolved, root) for root in path_roots):
        return _pass(4, f"{resolved} is in scope", ["resolve_path", "policy"])
    return _fail(
        4,
        ReasonCode.TARGET_OUT_OF_SCOPE,
        f"{resolved} is not in {path_roots}",
        ["resolve_path", "policy"],
    )


# --- 5. Risk is low -------------------------------------------------------


def check_risk_is_low(plan: FixPlan, evidence: EvidenceSource, policy: Policy) -> CheckResult:
    """Check base risk, raised one level when a unit's service is busy."""
    action = policy.actions[plan.operation]
    unit_roots = [root for root in action.scope_roots if not root.startswith("/")]

    if not unit_roots:
        return _risk_result(action.base_risk, "path action")

    try:
        state = evidence.service_state(plan.target.strip())
    except EvidenceTimeout:
        raise
    except EvidenceError as exc:
        return _unknown(5, ReasonCode.RISK_UNKNOWN, str(exc), ["service_state"])

    busy = state.get("busy")
    if not isinstance(busy, bool):
        return _unknown(
            5,
            ReasonCode.RISK_UNKNOWN,
            "Service state has no readable busy flag",
            ["service_state"],
        )
    risk = _raise_risk(action.base_risk) if busy else action.base_risk
    return _risk_result(risk, f"{plan.target} busy={busy}")


def _raise_risk(risk: Risk) -> Risk:
    index = _RISK_ORDER.index(risk)
    return _RISK_ORDER[min(index + 1, len(_RISK_ORDER) - 1)]


def _risk_result(risk: Risk, detail: str) -> CheckResult:
    if risk is Risk.HIGH:
        return _fail(5, ReasonCode.RISK_TOO_HIGH, f"final risk is {risk.value}", ["policy"])
    return _pass(5, f"final risk is {risk.value} ({detail})", ["policy"])


# --- 6. Can be undone -----------------------------------------------------


def check_can_be_undone(plan: FixPlan, evidence: EvidenceSource, policy: Policy) -> CheckResult:
    """Check the policy's recovery precondition holds now (Decision `0024`)."""
    precondition = policy.actions[plan.operation].recovery_precondition
    target = plan.target.strip()

    try:
        if precondition in {"quarantine_writable", "archive_space_free"}:
            return _path_precondition(precondition, target, evidence)
        if precondition == "unit_known":
            state = evidence.service_state(target)
            if "active_state" in state:
                return _pass(6, f"{target} is a known unit", ["service_state"])
            return _unknown(
                6,
                ReasonCode.RECOVERY_UNVERIFIED,
                f"{target} has no active_state",
                ["service_state"],
            )
        if precondition == "previous_version_checksum_ok":
            backup = evidence.backup_info(target)
            return _backup_precondition(target, backup)
    except EvidenceTimeout:
        raise
    except EvidenceError as exc:
        return _unknown(6, ReasonCode.RECOVERY_UNVERIFIED, str(exc), [precondition])

    return _unknown(
        6,
        ReasonCode.RECOVERY_UNVERIFIED,
        f"Unknown recovery precondition: {precondition}",
        ["policy"],
    )


def _path_precondition(precondition: str, target: str, evidence: EvidenceSource) -> CheckResult:
    info = evidence.path_info(target)
    value = info.get(precondition)
    if value is True:
        return _pass(6, f"{precondition} holds for {target}", ["path_info"])
    if value is False:
        return _fail(
            6, ReasonCode.NO_RECOVERY, f"{precondition} is false for {target}", ["path_info"]
        )
    return _unknown(
        6,
        ReasonCode.RECOVERY_UNVERIFIED,
        f"{precondition} is not reported for {target}",
        ["path_info"],
    )


def _backup_precondition(target: str, backup: Mapping[str, Any]) -> CheckResult:
    exists = backup.get("exists")
    checksum_matches = backup.get("checksum_matches")
    if exists is True and checksum_matches is True:
        return _pass(6, f"backup checksum matches for {target}", ["backup_info"])
    if exists is False or checksum_matches is False:
        return _fail(
            6,
            ReasonCode.NO_RECOVERY,
            f"backup unusable for {target} (exists={exists}, matches={checksum_matches})",
            ["backup_info"],
        )
    return _unknown(
        6,
        ReasonCode.RECOVERY_UNVERIFIED,
        f"backup state is not reported for {target}",
        ["backup_info"],
    )
