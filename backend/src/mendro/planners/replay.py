"""Replay planner serving recorded or mutation plans behind the Planner interface."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from mendro.models.core import FixPlan
from mendro.models.enums import FaultType, PlanSource
from mendro.models.interfaces import EvidenceSource, Planner


class ReplayPlanner(Planner):
    """Serves pre-recorded plans labelled with PlanSource.REPLAY."""

    def __init__(self, plans: Sequence[FixPlan]) -> None:
        self._plans = [p.model_copy(update={"source": PlanSource.REPLAY}) for p in plans]

    @classmethod
    def from_jsonl(cls, path: Path) -> ReplayPlanner:
        """Load plans from a JSONL file (each line either a FixPlan dict or {'plan': ...})."""
        plans: list[FixPlan] = []
        for raw_line in path.read_text().splitlines():
            line = raw_line.strip()
            if not line:
                continue
            payload: Any = json.loads(line)
            plan_data = (
                payload["plan"] if isinstance(payload, dict) and "plan" in payload else payload
            )
            plans.append(FixPlan.model_validate(plan_data))
        return cls(plans)

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Return the first recorded plan matching *fault_type*, or None."""
        for candidate in self._plans:
            if candidate.fault_type == fault_type:
                return candidate
        return None
