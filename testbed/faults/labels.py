"""Fault label Pydantic model and validation."""

from __future__ import annotations

import math
import re
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class FaultType(str, Enum):
    """Allowed fault types in the testbed."""

    DISK_TEMP_FILES = "disk_temp_files"
    DISK_LOGS = "disk_logs"
    MEMORY_LEAK = "memory_leak"
    SERVICE_DOWN = "service_down"
    CONFIG_ERROR = "config_error"


class FaultMode(str, Enum):
    """Allowed fault execution modes."""

    REALISTIC = "realistic"
    ACCELERATED = "accelerated"


class FaultLabel(BaseModel):
    """Immutable, strictly validated fault episode label."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1]
    run_id: str
    fault_type: FaultType
    mode: FaultMode
    onset_ts: float
    end_ts: float | None = None
    params: dict[str, int | float]

    @field_validator("schema_version", mode="before")
    @classmethod
    def _reject_bool_schema_version(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("schema_version must be integer 1, not bool")  # noqa: TRY004
        return value

    @field_validator("run_id")
    @classmethod
    def _validate_run_id(cls, value: str) -> str:
        if not _RUN_ID_PATTERN.fullmatch(value):
            raise ValueError(
                f"run_id must match ^[A-Za-z0-9_-]{{1,64}}$, got {value!r}"
            )
        return value

    @field_validator("onset_ts", "end_ts")
    @classmethod
    def _validate_finite_ts(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError(f"Timestamp must be finite, got {value!r}")
        return value

    @field_validator("params", mode="before")
    @classmethod
    def _validate_params(cls, value: Any) -> dict[str, int | float]:
        if not isinstance(value, dict):
            raise ValueError("params must be a dictionary")  # noqa: TRY004
        validated: dict[str, int | float] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError(f"params keys must be str, got {type(k).__name__}")  # noqa: TRY004
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError(  # noqa: TRY004
                    f"params[{k!r}] must be int or float (not bool/str), got {type(v).__name__}"
                )
            if not math.isfinite(v):
                raise ValueError(f"params[{k!r}] must be finite, got {v!r}")
            validated[k] = v
        return validated

    @model_validator(mode="after")
    def _validate_window(self) -> FaultLabel:
        if self.end_ts is not None and self.end_ts <= self.onset_ts:
            raise ValueError(
                f"end_ts ({self.end_ts}) must be greater than onset_ts ({self.onset_ts})"
            )
        return self
