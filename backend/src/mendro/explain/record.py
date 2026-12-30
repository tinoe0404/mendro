"""Local IncidentRecord model for explanation generation (Phase T8-3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from mendro.explain.reason_codes import REVERSIBLE_OPERATIONS
from mendro.models.core import Decision, FixPlan, Sample
from mendro.models.enums import CheckStatus, FaultType, ReasonCode

OutcomeKey = Literal[
    "APPROVE",
    "BLOCK",
    "DEFER",
    "no_plan",
    "not_run",
    "fixed",
    "fix_failed",
    "rolled_back",
    "undo_failed",
]


class IncidentRecord(BaseModel):
    """Frozen structured incident data used to build deterministic explanations.

    Kept inside mendro.explain per Decision D7 so backend/src/mendro/models/core.py
    remains unchanged in Phase T8.
    """

    model_config = ConfigDict(frozen=True)

    incident_id: str
    machine_id: str
    fault_type: FaultType
    opened_at: float
    closed_at: float | None = None
    plan: FixPlan | None = None
    decision: Decision | None = None
    outcome_key: OutcomeKey
    guard_reason_code: ReasonCode | None = None
    resources_insufficient: bool = False
    before_sample: Sample | None = None
    after_sample: Sample | None = None
    rolled_back: bool = False
    rollback_succeeded: bool | None = None
    action_error: str | None = None
    retry_of: str | None = None

    @model_validator(mode="after")
    def validate_outcome_invariants(self) -> IncidentRecord:
        """Validate outcome invariants for reversible actions and not_run reasons."""
        if self.outcome_key in {"rolled_back", "undo_failed"}:
            if self.plan is None:
                raise ValueError(f"{self.outcome_key} requires a plan for a reversible action")
            if self.plan.operation not in REVERSIBLE_OPERATIONS:
                raise ValueError(
                    f"{self.outcome_key} is not valid for non-reversible operation "
                    f"{self.plan.operation.value!r}; use fix_failed instead"
                )
        if self.outcome_key == "not_run":
            has_guard_reason = (
                self.guard_reason_code is not None and self.guard_reason_code is not ReasonCode.OK
            )
            has_decision_reason = self.decision is not None and any(
                r.status in {CheckStatus.FAIL, CheckStatus.UNKNOWN}
                and r.reason_code is not ReasonCode.OK
                for r in self.decision.results
            )
            if not has_guard_reason and not has_decision_reason:
                raise ValueError("not_run requires a guard_reason_code or failing/unknown check")
        return self
