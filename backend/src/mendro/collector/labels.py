"""Pydantic loader for the testbed fault label contract (docs/fault_label_schema.md)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

__all__ = ["FaultLabelSchema", "load_fault_label"]

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

AllowedFaultType = Literal[
    "disk_temp_files",
    "disk_logs",
    "memory_leak",
    "service_down",
    "config_error",
]
AllowedMode = Literal["realistic", "accelerated"]


class FaultLabelSchema(BaseModel):
    """Frozen Pydantic model matching docs/fault_label_schema.md (schema_version 1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1]
    run_id: str
    fault_type: AllowedFaultType
    mode: AllowedMode
    onset_ts: float
    end_ts: float | None
    params: dict[str, int | float]

    @field_validator("schema_version", mode="before")
    @classmethod
    def _reject_bool_schema_version(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("schema_version must be integer 1, not bool")
        return value

    @field_validator("run_id")
    @classmethod
    def _validate_run_id(cls, value: str) -> str:
        if not _RUN_ID_RE.match(value):
            raise ValueError("run_id must match ^[A-Za-z0-9_-]{1,64}$")
        return value

    @field_validator("onset_ts")
    @classmethod
    def _validate_onset_ts(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("onset_ts must be a finite number")
        return value

    @field_validator("end_ts")
    @classmethod
    def _validate_end_ts(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("end_ts must be a finite number when set")
        return value

    @field_validator("params")
    @classmethod
    def _validate_params(cls, value: dict[str, int | float]) -> dict[str, int | float]:
        for key, item in value.items():
            if isinstance(item, bool) or not math.isfinite(float(item)):
                raise ValueError(f"params[{key!r}] must be a finite int or float")
        return value

    @model_validator(mode="after")
    def _validate_time_order(self) -> FaultLabelSchema:
        if self.end_ts is not None and self.end_ts <= self.onset_ts:
            raise ValueError("end_ts must be strictly greater than onset_ts")
        return self


def load_fault_label(path: Path | str) -> FaultLabelSchema:
    """Read and validate a fault label JSON file against schema_version 1."""
    raw = Path(path).read_text(encoding="utf-8")
    return FaultLabelSchema.model_validate_json(raw)
