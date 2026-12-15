"""JSONL plan recorder with sidecar prompt spilling and replay size-cap enforcement."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from mendro.models.clock import Clock, SystemClock
from mendro.models.core import FixPlan
from mendro.planners.replay import MAX_REPLAY_FILE_BYTES, MAX_REPLAY_LINE_BYTES


class RecordingError(RuntimeError):
    """Raised when a recorded line or sidecar exceeds size limits or fails validation."""


class RecordedPlanEntry(BaseModel):
    """Frozen JSONL record produced by T4 LLM recorders."""

    model_config = ConfigDict(frozen=True)

    plan: FixPlan
    origin: Literal["recorded"] = "recorded"
    model_name: str
    model_digest: str | None = None
    backend: Literal["local", "cloud"]
    prompt: str | None = None
    prompt_ref: str | None = None
    evidence: dict[str, Any]
    timestamp: float
    platform: str = "macos"


class SidecarPromptEntry(BaseModel):
    """Frozen sidecar JSONL entry holding an overflowed prompt."""

    model_config = ConfigDict(frozen=True)

    prompt_ref: str
    prompt: str


def _serialize_line(model: BaseModel) -> bytes:
    payload = model.model_dump(mode="json", exclude_none=True)
    line = json.dumps(payload, separators=(",", ":"), sort_keys=True) + "\n"
    return line.encode("utf-8")


def _append_bounded_line(path: Path, line_bytes: bytes, *, label: str) -> None:
    if len(line_bytes) > MAX_REPLAY_LINE_BYTES:
        raise RecordingError(
            f"{label} line ({len(line_bytes)} bytes) exceeds "
            f"MAX_REPLAY_LINE_BYTES ({MAX_REPLAY_LINE_BYTES})"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_size = path.stat().st_size if path.is_file() else 0
    if existing_size + len(line_bytes) > MAX_REPLAY_FILE_BYTES:
        raise RecordingError(
            f"{label} file {path} would exceed MAX_REPLAY_FILE_BYTES ({MAX_REPLAY_FILE_BYTES})"
        )
    with path.open("ab") as handle:
        handle.write(line_bytes)


def read_sidecar_prompts(sidecar_path: Path) -> dict[str, str]:
    """Read and validate sidecar prompt entries with replay size caps and Pydantic."""
    if not sidecar_path.is_file():
        raise RecordingError(f"Sidecar file not found or not a regular file: {sidecar_path}")
    if sidecar_path.stat().st_size > MAX_REPLAY_FILE_BYTES:
        raise RecordingError(
            f"Sidecar file {sidecar_path} exceeds max file size ({MAX_REPLAY_FILE_BYTES} bytes)"
        )

    prompts: dict[str, str] = {}
    with sidecar_path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            if len(raw_line.encode("utf-8")) > MAX_REPLAY_LINE_BYTES:
                raise RecordingError(
                    f"Sidecar line {line_no} exceeds max line size ({MAX_REPLAY_LINE_BYTES} bytes)"
                )
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                payload: Any = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise RecordingError(
                    f"Malformed JSON on sidecar line {line_no} of {sidecar_path}: {exc}"
                ) from exc
            if not isinstance(payload, dict):
                raise RecordingError(
                    f"Expected JSON object on sidecar line {line_no} of {sidecar_path}"
                )
            try:
                item = SidecarPromptEntry.model_validate(payload)
            except ValidationError as exc:
                raise RecordingError(
                    f"Invalid sidecar entry on line {line_no} of {sidecar_path}: {exc}"
                ) from exc
            prompts[item.prompt_ref] = item.prompt
    return prompts


class PlanRecorderWriter:
    """Appends RecordedPlanEntry lines to JSONL, spilling oversized prompts to a sidecar."""

    def __init__(self, clock: Clock | None = None) -> None:
        self._clock = clock if clock is not None else SystemClock()

    def now(self) -> float:
        """Return current POSIX timestamp from the injected clock."""
        return self._clock.now()

    def write_record(self, entry: RecordedPlanEntry, path: Path) -> RecordedPlanEntry:
        """Write *entry* to *path*, spilling prompt to sidecar if needed and failing loudly if still > cap."""
        final_entry = entry
        line_bytes = _serialize_line(final_entry)

        if len(line_bytes) > MAX_REPLAY_LINE_BYTES and final_entry.prompt is not None:
            digest = hashlib.sha256(final_entry.prompt.encode("utf-8")).hexdigest()[:16]
            ref = f"prompt-{digest}"
            sidecar_path = path.with_suffix(".prompts.jsonl")
            sidecar_entry = SidecarPromptEntry(prompt_ref=ref, prompt=final_entry.prompt)
            sidecar_bytes = _serialize_line(sidecar_entry)

            final_entry = final_entry.model_copy(update={"prompt": None, "prompt_ref": ref})
            line_bytes = _serialize_line(final_entry)
            if len(line_bytes) > MAX_REPLAY_LINE_BYTES:
                raise RecordingError(
                    f"Recorded line ({len(line_bytes)} bytes) still exceeds "
                    f"MAX_REPLAY_LINE_BYTES ({MAX_REPLAY_LINE_BYTES}) after spilling prompt"
                )
            _append_bounded_line(sidecar_path, sidecar_bytes, label="Sidecar")

        _append_bounded_line(path, line_bytes, label="Recorded")
        return final_entry
