"""Ordered planner chain implementing the rule-table-first fallback order."""

from __future__ import annotations

from collections.abc import Sequence

from mendro.models.core import FixPlan
from mendro.models.enums import FaultType
from mendro.models.interfaces import EvidenceSource, Planner


class PlannerChain(Planner):
    """Tries planners in order and returns the first non-None FixPlan."""

    def __init__(self, planners: Sequence[Planner]) -> None:
        self._planners = list(planners)

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Return the first plan produced by the configured planners, or None."""
        for planner in self._planners:
            result = planner.plan(fault_type, evidence)
            if result is not None:
                return result
        return None
