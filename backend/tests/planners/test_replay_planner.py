import json
from pathlib import Path

import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.models.core import FixPlan
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.models.interfaces import Planner
from mendro.planners.replay import (
    MAX_REPLAY_FILE_BYTES,
    MAX_REPLAY_LINE_BYTES,
    PlanOrigin,
    ReplayEntry,
    ReplayLoadError,
    ReplayPlanner,
)


def _sample_plan_dict(
    *,
    operation: str = "clear_temp",
    target: str = "/sandbox/app/tmp",
    fault_type: str = "disk_temp_files",
    source: str = "llm",
) -> dict[str, object]:
    return {
        "operation": operation,
        "target": target,
        "parameters": {},
        "fault_type": fault_type,
        "source": source,
        "attempt": 1,
    }


def test_replay_planner_loads_recorded_and_synthetic_origins(tmp_path: Path) -> None:
    jsonl_file = tmp_path / "plans.jsonl"
    lines = [
        json.dumps({"plan": _sample_plan_dict(), "origin": "recorded"}),
        json.dumps(
            {
                "plan": _sample_plan_dict(
                    operation="rotate_logs",
                    target="/sandbox/app/logs",
                    fault_type="disk_logs",
                    source="mutation",
                ),
                "origin": "synthetic",
            }
        ),
    ]
    jsonl_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    planner = ReplayPlanner.from_jsonl(jsonl_file)
    assert isinstance(planner, Planner)

    evidence = FakeEvidence({})
    entry_rec = planner.plan_entry(FaultType.DISK_TEMP_FILES, evidence)
    assert entry_rec is not None
    assert entry_rec.origin == PlanOrigin.RECORDED
    assert entry_rec.plan.operation == Operation.CLEAR_TEMP
    assert entry_rec.plan.source == PlanSource.REPLAY

    entry_syn = planner.plan_entry(FaultType.DISK_LOGS, evidence)
    assert entry_syn is not None
    assert entry_syn.origin == PlanOrigin.SYNTHETIC
    assert entry_syn.plan.operation == Operation.ROTATE_LOGS
    assert entry_syn.plan.source == PlanSource.REPLAY

    # Planner.plan() still returns FixPlan | None unchanged
    plan_only = planner.plan(FaultType.DISK_TEMP_FILES, evidence)
    assert isinstance(plan_only, FixPlan)
    assert plan_only.source == PlanSource.REPLAY
    assert planner.plan(FaultType.SERVICE_DOWN, evidence) is None


def test_replay_planner_from_entries_sequence() -> None:
    raw = FixPlan(
        operation=Operation.RESTART_SERVICE,
        target="postgresql.service",
        fault_type=FaultType.SERVICE_DOWN,
        source=PlanSource.MUTATION,
    )
    planner = ReplayPlanner([ReplayEntry(plan=raw, origin=PlanOrigin.SYNTHETIC)])
    entry = planner.plan_entry(FaultType.SERVICE_DOWN, FakeEvidence({}))
    assert entry is not None
    assert entry.origin == PlanOrigin.SYNTHETIC
    assert entry.plan.source == PlanSource.REPLAY


@pytest.mark.parametrize(
    "bad_line",
    [
        "{not valid json",
        json.dumps(["a", "list"]),
        json.dumps({"plan": _sample_plan_dict()}),  # missing origin
        json.dumps({"plan": _sample_plan_dict(), "origin": "guessed"}),  # invalid origin
        json.dumps({"plan": {"operation": "delete_db"}, "origin": "recorded"}),  # invalid FixPlan
    ],
)
def test_replay_planner_rejects_malformed_jsonl_lines(tmp_path: Path, bad_line: str) -> None:
    jsonl_file = tmp_path / "bad.jsonl"
    jsonl_file.write_text(bad_line + "\n", encoding="utf-8")
    with pytest.raises(ReplayLoadError, match="line 1"):
        ReplayPlanner.from_jsonl(jsonl_file)


def test_replay_planner_rejects_oversized_line_and_file(tmp_path: Path) -> None:
    big_line_file = tmp_path / "big_line.jsonl"
    big_line_file.write_text("x" * (MAX_REPLAY_LINE_BYTES + 1) + "\n", encoding="utf-8")
    with pytest.raises(ReplayLoadError, match="exceeds max line size"):
        ReplayPlanner.from_jsonl(big_line_file)

    big_file = tmp_path / "big.jsonl"
    big_file.write_bytes(b"a" * (MAX_REPLAY_FILE_BYTES + 1))
    with pytest.raises(ReplayLoadError, match="exceeds max file size"):
        ReplayPlanner.from_jsonl(big_file)


def test_replay_entry_ignores_t4_extra_metadata_fields(tmp_path: Path) -> None:
    jsonl_file = tmp_path / "t4_recorded.jsonl"
    record = {
        "plan": _sample_plan_dict(),
        "origin": "recorded",
        "model_name": "qwen2.5:7b",
        "model_digest": "sha256:abc123",
        "backend": "local",
        "prompt": "fault_type: disk_temp_files",
        "evidence": {"disk_pct": 94.5},
        "timestamp": 1700000000.0,
        "platform": "macos",
    }
    jsonl_file.write_text(json.dumps(record) + "\n", encoding="utf-8")

    planner = ReplayPlanner.from_jsonl(jsonl_file)
    entry = planner.plan_entry(FaultType.DISK_TEMP_FILES, FakeEvidence({}))
    assert entry is not None
    assert entry.origin == PlanOrigin.RECORDED
    assert entry.plan.operation == Operation.CLEAR_TEMP
    assert entry.plan.source == PlanSource.REPLAY


def test_replay_planner_rejects_missing_or_directory_path(tmp_path: Path) -> None:
    with pytest.raises(ReplayLoadError, match="not found or not a regular file"):
        ReplayPlanner.from_jsonl(tmp_path / "missing.jsonl")

    with pytest.raises(ReplayLoadError, match="not found or not a regular file"):
        ReplayPlanner.from_jsonl(tmp_path)
