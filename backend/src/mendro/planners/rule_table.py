"""Deterministic rule-table planner mapping FaultType to FixPlan."""

from __future__ import annotations

from mendro.config.settings import MatcherSettings
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.matcher.signatures import match_fault
from mendro.models.core import FixPlan, Policy
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.models.interfaces import EvidenceSource, Planner

FAULT_TO_OPERATION: dict[FaultType, Operation] = {
    FaultType.DISK_TEMP_FILES: Operation.CLEAR_TEMP,
    FaultType.DISK_LOGS: Operation.ROTATE_LOGS,
    FaultType.MEMORY_LEAK: Operation.RESTART_APPLICATION,
    FaultType.SERVICE_DOWN: Operation.RESTART_SERVICE,
    FaultType.CONFIG_ERROR: Operation.ROLLBACK_CONFIG,
}


class RuleTablePlanner(Planner):
    """Maps matched faults to typed FixPlans using the closed rule table."""

    def __init__(
        self,
        policy: Policy,
        tracker: FolderGrowthTracker | None = None,
        mem_tracker: ProcessMemoryTracker | None = None,
        config_paths: list[str] | None = None,
        settings: MatcherSettings | None = None,
    ) -> None:
        self._policy = policy
        self._tracker = tracker if tracker is not None else FolderGrowthTracker()
        self._mem_tracker = mem_tracker if mem_tracker is not None else ProcessMemoryTracker()
        self._config_paths = config_paths
        self._settings = settings

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Match *fault_type* against *evidence* and return a FixPlan, or None if unmatched."""
        matched = match_fault(
            fault_type,
            evidence,
            self._policy,
            self._tracker,
            mem_tracker=self._mem_tracker,
            config_paths=self._config_paths,
            settings=self._settings,
        )
        operation = FAULT_TO_OPERATION.get(matched.fault_type)
        if operation is None or matched.target is None:
            return None
        return FixPlan(
            operation=operation,
            target=matched.target,
            parameters={},
            fault_type=matched.fault_type,
            source=PlanSource.RULE,
            attempt=1,
        )
