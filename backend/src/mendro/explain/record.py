"""Local IncidentRecord model for explanation generation (Phase T8-3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from mendro.explain.reason_codes import REVERSIBLE_OPERATIONS
from mendro.models.core import Decision, FixPlan, Sample
from mendro.models.enums import FaultType, ReasonCode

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
        """Reject rolled_back for restart actions or when no plan is present."""
        if self.outcome_key == "rolled_back":
            if self.plan is None:
                raise ValueError("rolled_back requires a plan for a reversible action")
            if self.plan.operation not in REVERSIBLE_OPERATIONS:
                raise ValueError(
                    f"rolled_back is not valid for non-reversible operation "
                    f"{self.plan.operation.value!r}; use fix_failed instead"
                )
        return self
