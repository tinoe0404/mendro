"""Replay planner serving recorded or synthetic plans behind the Planner interface."""

from __future__ import annotations

import json
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from mendro.models.core import FixPlan
from mendro.models.enums import FaultType, PlanSource
from mendro.models.interfaces import EvidenceSource, Planner

MAX_REPLAY_FILE_BYTES: int = 1_048_576
MAX_REPLAY_LINE_BYTES: int = 16_384


class ReplayLoadError(ValueError):
    """Raised when a replay JSONL file or entry is malformed or exceeds size limits."""


class PlanOrigin(StrEnum):
    """Origin of a replayed plan (distinct from PlanSource.REPLAY on FixPlan)."""

    RECORDED = "recorded"
    SYNTHETIC = "synthetic"


class ReplayEntry(BaseModel):
    """Frozen replay record pairing a FixPlan with its recorded or synthetic origin."""

    model_config = ConfigDict(frozen=True)

    plan: FixPlan
    origin: PlanOrigin


class ReplayPlanner(Planner):
    """Serves pre-recorded or synthetic plans labelled with PlanSource.REPLAY."""

    def __init__(self, entries: Sequence[ReplayEntry]) -> None:
        self._entries = [
            ReplayEntry(
                plan=entry.plan.model_copy(update={"source": PlanSource.REPLAY}),
                origin=entry.origin,
            )
            for entry in entries
        ]

    @classmethod
    def from_jsonl(cls, path: Path) -> ReplayPlanner:
        """Load and validate ReplayEntry records line by line from a JSONL file."""
        if not path.is_file():
            raise ReplayLoadError(f"Replay file not found or not a regular file: {path}")
        if path.stat().st_size > MAX_REPLAY_FILE_BYTES:
            raise ReplayLoadError(
                f"Replay file {path} exceeds max file size ({MAX_REPLAY_FILE_BYTES} bytes)"
            )

        entries: list[ReplayEntry] = []
        with path.open("r", encoding="utf-8") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                if len(raw_line.encode("utf-8")) > MAX_REPLAY_LINE_BYTES:
                    raise ReplayLoadError(
                        f"Replay line {line_no} exceeds max line size "
                        f"({MAX_REPLAY_LINE_BYTES} bytes)"
                    )
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    payload: Any = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ReplayLoadError(
                        f"Malformed JSON on line {line_no} of {path}: {exc}"
                    ) from exc
                if not isinstance(payload, dict):
                    raise ReplayLoadError(
                        f"Expected JSON object on line {line_no} of {path}, "
                        f"got {type(payload).__name__}"
                    )
                try:
                    entry = ReplayEntry.model_validate(payload)
                except ValidationError as exc:
                    raise ReplayLoadError(
                        f"Invalid replay entry on line {line_no} of {path}: {exc}"
                    ) from exc
                entries.append(entry)
        return cls(entries)

    def plan_entry(self, fault_type: FaultType, evidence: EvidenceSource) -> ReplayEntry | None:
        """Return the first matching ReplayEntry (with origin), or None."""
        for candidate in self._entries:
            if candidate.plan.fault_type == fault_type:
                return candidate
        return None

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Return the first recorded/synthetic FixPlan matching *fault_type*, or None."""
        entry = self.plan_entry(fault_type, evidence)
        return entry.plan if entry is not None else None
