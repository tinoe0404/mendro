"""Tests for fault label schema and FaultLabel model validation."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from testbed.faults.labels import FaultLabel


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": 1,
        "run_id": "run_001",
        "fault_type": "disk_temp_files",
        "mode": "accelerated",
        "onset_ts": 1000.0,
        "end_ts": 1300.0,
        "params": {"export_per_min": 12.0, "target_disk_pct": 90},
    }
    data.update(overrides)
    return data


class TestFaultLabelModel:
    """Validation and immutability tests for FaultLabel."""

    def test_valid_round_trip_json(self) -> None:
        label = FaultLabel(**_valid_payload())
        raw = label.model_dump_json()
        restored = FaultLabel.model_validate_json(raw)
        assert restored == label

    def test_model_is_frozen(self) -> None:
        label = FaultLabel(**_valid_payload())
        with pytest.raises(ValidationError):
            label.run_id = "other"  # type: ignore[misc]

    @pytest.mark.parametrize("bad_version", [0, 2, -1, "1"])
    def test_rejects_bad_schema_version(self, bad_version: Any) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(schema_version=bad_version))

    def test_rejects_unknown_fault_type(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(fault_type="cpu_burn"))

    def test_rejects_unknown_mode(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(mode="turbo"))

    @pytest.mark.parametrize(
        "bad_run_id",
        [
            "",
            "../x",
            "a/b",
            "a.b",
            "a" * 65,
            "has space",
            "a\\b",
        ],
    )
    def test_rejects_bad_run_id(self, bad_run_id: str) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(run_id=bad_run_id))

    @pytest.mark.parametrize(
        "bad_ts",
        [float("nan"), float("inf"), float("-inf")],
    )
    def test_rejects_non_finite_onset_and_end(self, bad_ts: float) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(onset_ts=bad_ts, end_ts=None))
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(onset_ts=1000.0, end_ts=bad_ts))

    @pytest.mark.parametrize("end_ts", [1000.0, 999.0])
    def test_rejects_end_ts_not_greater_than_onset(self, end_ts: float) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(onset_ts=1000.0, end_ts=end_ts))

    def test_accepts_none_end_ts(self) -> None:
        label = FaultLabel(**_valid_payload(end_ts=None))
        assert label.end_ts is None

    @pytest.mark.parametrize(
        "bad_params",
        [
            {"flag": True},
            {"flag": False},
            {"text": "abc"},
            {"nan_val": float("nan")},
            {"inf_val": float("inf")},
        ],
    )
    def test_rejects_invalid_params_values(self, bad_params: dict[str, Any]) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(params=bad_params))

    def test_rejects_extra_fields(self) -> None:
        with pytest.raises(ValidationError):
            FaultLabel(**_valid_payload(extra_field="nope"))
