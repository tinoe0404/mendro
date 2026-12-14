"""Fault label Pydantic model and atomic append-only LabelStore."""

from __future__ import annotations

import math
import os
import re
import tempfile
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Protocol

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


class Clock(Protocol):
    """Minimal clock protocol returning POSIX seconds."""

    def time(self) -> float: ...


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


class LabelStore:
    """Atomic, append-only store for FaultLabel JSON files.

    Never creates parent directories, never follows symlinks, and never
    deletes label files.
    """

    def __init__(self, labels_dir: Path, clock: Clock) -> None:
        if labels_dir.is_symlink():
            raise ValueError(f"Refusing symlinked labels_dir: {labels_dir}")
        if not labels_dir.exists() or not labels_dir.is_dir():
            raise FileNotFoundError(
                f"labels_dir does not exist or is not a directory: {labels_dir}"
            )
        self._labels_dir = labels_dir
        self._resolved_dir = labels_dir.resolve()
        self._clock = clock

    def _label_path(self, run_id: str) -> Path:
        if not _RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError(
                f"run_id must match ^[A-Za-z0-9_-]{{1,64}}$, got {run_id!r}"
            )
        if self._labels_dir.is_symlink():
            raise ValueError(f"Refusing symlinked labels_dir: {self._labels_dir}")
        candidate = self._labels_dir / f"{run_id}.json"
        if candidate.is_symlink():
            raise ValueError(f"Refusing symlinked label file: {candidate}")
        resolved = candidate.resolve()
        if resolved.parent != self._resolved_dir:
            raise ValueError(
                f"Label path {resolved} escapes labels_dir {self._resolved_dir}"
            )
        return resolved

    def _atomic_write(
        self, target: Path, content: str, *, exclusive: bool = False
    ) -> None:
        """Write content atomically via a temp file in labels_dir.

        When exclusive=True, uses os.link(tmp.name, target) so an existing target
        raises FileExistsError atomically. When exclusive=False, uses os.replace.
        NamedTemporaryFile(delete=True) cleans up the temp path on exit.
        """
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self._resolved_dir,
            prefix=f".{target.stem}.",
            suffix=".tmp",
            delete=True,
        ) as tmp:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            if exclusive:
                os.link(tmp.name, target)
            else:
                os.replace(tmp.name, target)

    def start(
        self,
        run_id: str,
        fault_type: FaultType,
        mode: FaultMode,
        params: dict[str, int | float],
    ) -> FaultLabel:
        """Create a new running label file atomically. Refuses if run_id exists."""
        onset_ts = float(self._clock.time())
        label = FaultLabel(
            schema_version=1,
            run_id=run_id,
            fault_type=fault_type,
            mode=mode,
            onset_ts=onset_ts,
            end_ts=None,
            params=params,
        )
        target = self._label_path(run_id)
        if target.exists():
            raise FileExistsError(f"Label for run_id {run_id!r} already exists")
        self._atomic_write(
            target, label.model_dump_json(indent=2) + "\n", exclusive=True
        )
        return label

    def complete(
        self,
        run_id: str,
        *,
        extra_params: dict[str, int | float] | None = None,
    ) -> FaultLabel:
        """Complete an existing running label by setting end_ts from the clock."""
        target = self._label_path(run_id)
        if not target.exists():
            raise FileNotFoundError(f"Label for run_id {run_id!r} not found")
        existing = self.load(run_id)
        if existing.end_ts is not None:
            raise ValueError(f"Label for run_id {run_id!r} is already completed")
        end_ts = float(self._clock.time())
        merged_params = dict(existing.params)
        if extra_params:
            merged_params.update(extra_params)
        completed = FaultLabel(
            schema_version=existing.schema_version,
            run_id=existing.run_id,
            fault_type=existing.fault_type,
            mode=existing.mode,
            onset_ts=existing.onset_ts,
            end_ts=end_ts,
            params=merged_params,
        )
        self._atomic_write(target, completed.model_dump_json(indent=2) + "\n")
        return completed

    def load(self, run_id: str) -> FaultLabel:
        """Load and validate a label file by run_id."""
        target = self._label_path(run_id)
        if not target.exists():
            raise FileNotFoundError(f"Label for run_id {run_id!r} not found")
        raw = target.read_text(encoding="utf-8")
        return FaultLabel.model_validate_json(raw)

    def list_runs(self) -> list[str]:
        """Return sorted valid run_ids present in labels_dir."""
        if self._labels_dir.is_symlink():
            raise ValueError(f"Refusing symlinked labels_dir: {self._labels_dir}")
        runs: list[str] = []
        for entry in self._labels_dir.iterdir():
            if entry.is_symlink() or not entry.is_file():
                continue
            if entry.name.startswith(".") or entry.suffix != ".json":
                continue
            stem = entry.stem
            if _RUN_ID_PATTERN.fullmatch(stem):
                runs.append(stem)
        return sorted(runs)
