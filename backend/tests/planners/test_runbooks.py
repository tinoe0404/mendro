"""Tests validating the structured runbook entries for T4 RAG."""

import json
from pathlib import Path

from mendro.models.enums import FaultType, Operation

RUNBOOKS_PATH = (
    Path(__file__).resolve().parents[2] / "src" / "mendro" / "planners" / "runbooks.json"
)


def test_runbooks_count_structure_and_operation_allowlist() -> None:
    assert RUNBOOKS_PATH.is_file(), f"Missing runbooks file: {RUNBOOKS_PATH}"
    entries = json.loads(RUNBOOKS_PATH.read_text(encoding="utf-8"))
    assert isinstance(entries, list)
    assert 20 <= len(entries) <= 30

    valid_ops = {op.value for op in Operation}
    valid_faults = {ft.value for ft in FaultType}
    seen_ids: set[str] = set()
    covered_faults: set[str] = set()

    for entry in entries:
        assert isinstance(entry, dict)
        entry_id = entry["id"]
        assert isinstance(entry_id, str) and entry_id.strip()
        assert entry_id not in seen_ids
        seen_ids.add(entry_id)

        assert entry["fault_type"] in valid_faults
        covered_faults.add(entry["fault_type"])

        recommended = entry["recommended_operation"]
        assert recommended is None or recommended in valid_ops

        assert isinstance(entry["title"], str) and entry["title"].strip()
        assert isinstance(entry["guidance"], str) and entry["guidance"].strip()
        assert isinstance(entry["safe_boundary"], str) and entry["safe_boundary"].strip()

    # All five concrete faults must be represented in the runbook corpus.
    for concrete_fault in valid_faults - {FaultType.UNKNOWN.value}:
        assert concrete_fault in covered_faults
