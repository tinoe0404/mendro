"""Contract tests for mendro.collector.labels against docs/fault_label_schema.md."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from mendro.collector.labels import FaultLabelSchema, load_fault_label

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOCS_EXAMPLE = _REPO_ROOT / "docs" / "examples" / "fault_label_example.json"
_FIXTURE_EXAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "fault_label_example.json"


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": 1,
        "run_id": "20261129T120000Z_disk_temp_files_acc",
        "fault_type": "disk_temp_files",
        "mode": "accelerated",
        "onset_ts": 1000.0,
        "end_ts": 1300.0,
        "params": {"export_per_min": 12.0, "target_disk_pct": 90},
    }
    data.update(overrides)
    return data


class TestFaultLabelContract:
    def test_fixture_matches_docs_example_exactly(self) -> None:
        assert _FIXTURE_EXAMPLE.read_text(encoding="utf-8") == _DOCS_EXAMPLE.read_text(
            encoding="utf-8"
        )

    def test_loads_shared_example_label(self) -> None:
        label = load_fault_label(_FIXTURE_EXAMPLE)
        assert label.schema_version == 1
        assert label.run_id == "20261129T120000Z_disk_temp_files_acc"
        assert label.fault_type == "disk_temp_files"
        assert label.mode == "accelerated"
        assert label.onset_ts == 1795953600.0
        assert label.end_ts == 1795954200.0
        assert label.params == {"export_per_min": 12.0, "target_disk_pct": 90}

    @pytest.mark.parametrize("bad_version", [0, 2, "1", True])
    def test_rejects_schema_version_other_than_1(self, bad_version: Any) -> None:
        with pytest.raises(ValidationError):
            FaultLabelSchema(**_valid_payload(schema_version=bad_version))

    def test_accepts_null_end_ts(self) -> None:
        label = FaultLabelSchema(**_valid_payload(end_ts=None))
        assert label.end_ts is None

    @pytest.mark.parametrize("bad_end_ts", [1000.0, 999.0])
    def test_rejects_end_ts_not_after_onset_ts(self, bad_end_ts: float) -> None:
        with pytest.raises(ValidationError):
            FaultLabelSchema(**_valid_payload(onset_ts=1000.0, end_ts=bad_end_ts))

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabelSchema(**_valid_payload(extra_field="nope"))
