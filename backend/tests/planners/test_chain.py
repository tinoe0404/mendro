from mendro.evidence.fake import FakeEvidence
from mendro.models.core import FixPlan
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.models.interfaces import EvidenceSource, Planner
from mendro.planners.chain import PlannerChain


class _StubPlanner(Planner):
    def __init__(self, result: FixPlan | None) -> None:
        self._result = result
        self.called = 0

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        self.called += 1
        return self._result


def test_planner_chain_stops_at_first_non_none_plan() -> None:
    first_plan = FixPlan(
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        fault_type=FaultType.DISK_TEMP_FILES,
        source=PlanSource.RULE,
    )
    second_plan = FixPlan(
        operation=Operation.ROTATE_LOGS,
        target="/sandbox/app/logs",
        fault_type=FaultType.DISK_LOGS,
        source=PlanSource.LLM,
    )
    p1 = _StubPlanner(first_plan)
    p2 = _StubPlanner(second_plan)
    chain = PlannerChain([p1, p2])

    result = chain.plan(FaultType.DISK_TEMP_FILES, FakeEvidence({}))
    assert result == first_plan
    assert p1.called == 1
    assert p2.called == 0


def test_planner_chain_falls_back_and_returns_none_when_all_none() -> None:
    p1 = _StubPlanner(None)
    p2 = _StubPlanner(None)
    chain = PlannerChain([p1, p2])

    assert chain.plan(FaultType.UNKNOWN, FakeEvidence({})) is None
    assert p1.called == 1
    assert p2.called == 1
