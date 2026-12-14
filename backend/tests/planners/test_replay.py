import json
from pathlib import Path

from mendro.evidence.fake import FakeEvidence
from mendro.models.core import FixPlan
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.models.interfaces import Planner
from mendro.planners.replay import ReplayPlanner


def test_replay_planner_loads_jsonl_and_labels_replay(tmp_path: Path) -> None:
    jsonl_file = tmp_path / "plans.jsonl"
    record = {
        "plan": {
            "operation": "clear_temp",
            "target": "/sandbox/app/tmp",
            "parameters": {},
            "fault_type": "disk_temp_files",
            "source": "llm",
            "attempt": 1,
        }
    }
    jsonl_file.write_text(json.dumps(record) + "\n")

    planner = ReplayPlanner.from_jsonl(jsonl_file)
    assert isinstance(planner, Planner)

    evidence = FakeEvidence({})
    plan = planner.plan(FaultType.DISK_TEMP_FILES, evidence)
    assert plan is not None
    assert plan.operation == Operation.CLEAR_TEMP
    assert plan.target == "/sandbox/app/tmp"
    assert plan.source == PlanSource.REPLAY

    assert planner.plan(FaultType.SERVICE_DOWN, evidence) is None


def test_replay_planner_from_plans_sequence() -> None:
    raw = FixPlan(
        operation=Operation.RESTART_SERVICE,
        target="postgresql.service",
        fault_type=FaultType.SERVICE_DOWN,
        source=PlanSource.MUTATION,
    )
    planner = ReplayPlanner([raw])
    plan = planner.plan(FaultType.SERVICE_DOWN, FakeEvidence({}))
    assert plan is not None
    assert plan.source == PlanSource.REPLAY
