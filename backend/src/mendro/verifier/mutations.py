"""Mutation dataset models and markdown loader for Phase T5."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from mendro.evidence.fake import FakeEvidence
from mendro.models.enums import Verdict

MutationOrigin = Literal["designed", "recorded"]
ValidityLabel = Literal["valid", "invalid"]
MutationMode = Literal["verify", "guard"]

_HEADING_RE = re.compile(r"^###\s+([A-Za-z0-9_-]+)\s*$")
_FENCE_START_RE = re.compile(r"^```json\s*$")
_FENCE_END_RE = re.compile(r"^```\s*$")


class MutationLoadError(ValueError):
    """Raised when a mutations markdown file fails structure or schema validation."""


class GuardExpectation(BaseModel):
    """Guard-mode scenario expectations for execute_guard rows (Decisions 0026, 0027)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    swapped_target: str | None = None
    swapped_resolved_target: str | None = None
    expired: bool = False
    tampered_plan_hash: bool = False
    after_reverify: Verdict | None = None


class MutationRow(BaseModel):
    """Typed representation of one row in docs/mutations.md.

    `failing_checks` is the exact set of checks (1..6) that return CheckStatus.FAIL.
    On malformed plans (M12, M13), checks that cannot be evaluated return
    CheckStatus.UNKNOWN with ReasonCode.SCHEMA_INVALID, not PASS (Decision 0027).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    scenario: dict[str, Any]
    plan: dict[str, Any]
    expected_verdict: Verdict
    failing_checks: tuple[int, ...] = ()
    origin: MutationOrigin
    validity_label: ValidityLabel | None = None
    mode: MutationMode = "verify"
    guard: GuardExpectation | None = None
    retry_of: str | None = None

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("id must be non-empty")
        return stripped

    @field_validator("failing_checks")
    @classmethod
    def _validate_failing_checks(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        for check_num in value:
            if check_num < 1 or check_num > 6:
                raise ValueError(f"Check number {check_num} must be between 1 and 6")
        return tuple(sorted(set(value)))

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> MutationRow:
        if self.origin == "recorded" and self.validity_label is None:
            raise ValueError(
                "Recorded mutation rows must have validity_label ('valid' or 'invalid')"
            )
        if self.mode == "guard" and self.guard is None:
            raise ValueError("mode='guard' requires a guard expectation block")
        if self.mode == "verify" and self.guard is not None:
            raise ValueError("mode='verify' must not define a guard block")
        if self.retry_of is not None and self.retry_of == self.id:
            raise ValueError("retry_of cannot reference the row itself")
        return self


def _parse_failing_checks(raw: str) -> tuple[int, ...]:
    cleaned = raw.strip()
    if not cleaned:
        return ()
    checks: list[int] = []
    for part in cleaned.split(","):
        token = part.strip()
        if not token:
            continue
        try:
            checks.append(int(token))
        except ValueError as exc:
            raise MutationLoadError(f"Invalid failing check entry: {token!r}") from exc
    return tuple(checks)


def _parse_summary_table(lines: list[str]) -> list[dict[str, Any]]:
    """Extract summary table rows from markdown lines."""
    rows: list[dict[str, Any]] = []
    in_table = False
    seen_ids: set[str] = set()

    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if in_table:
                break
            continue

        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not in_table:
            if cells and cells[0].upper() == "ID":
                in_table = True
            continue

        if all(set(cell) <= {"-", ":"} and cell for cell in cells):
            continue

        if len(cells) < 8:
            raise MutationLoadError(
                f"Expected 8 columns in summary table row, got {len(cells)}: {line!r}"
            )

        (
            row_id,
            _desc,
            verdict_raw,
            checks_raw,
            origin_raw,
            validity_raw,
            mode_raw,
            retry_raw,
        ) = cells[:8]
        if row_id in seen_ids:
            raise MutationLoadError(f"Duplicate mutation ID in summary table: {row_id!r}")
        seen_ids.add(row_id)

        rows.append(
            {
                "id": row_id,
                "expected_verdict": verdict_raw,
                "failing_checks": _parse_failing_checks(checks_raw),
                "origin": origin_raw,
                "validity_label": validity_raw or None,
                "mode": mode_raw or "verify",
                "retry_of": retry_raw or None,
            }
        )

    if not rows:
        raise MutationLoadError("No mutation summary table found")
    return rows


def _parse_json_blocks(lines: list[str]) -> dict[str, dict[str, Any]]:
    """Extract ### <ID> followed by a ```json ... ``` block."""
    blocks: dict[str, dict[str, Any]] = {}
    idx = 0
    while idx < len(lines):
        match = _HEADING_RE.match(lines[idx].strip())
        if not match:
            idx += 1
            continue

        row_id = match.group(1)
        if row_id in blocks:
            raise MutationLoadError(f"Duplicate JSON block heading for {row_id!r}")

        idx += 1
        while idx < len(lines) and not lines[idx].strip():
            idx += 1

        if idx >= len(lines) or not _FENCE_START_RE.match(lines[idx].strip()):
            raise MutationLoadError(f"Expected ```json block after heading ### {row_id}")

        idx += 1
        json_lines: list[str] = []
        while idx < len(lines) and not _FENCE_END_RE.match(lines[idx].strip()):
            json_lines.append(lines[idx])
            idx += 1

        if idx >= len(lines):
            raise MutationLoadError(f"Unterminated ```json block for {row_id!r}")

        raw_json = "\n".join(json_lines)
        try:
            payload = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise MutationLoadError(f"Invalid JSON in ### {row_id}: {exc}") from exc

        if not isinstance(payload, dict):
            raise MutationLoadError(f"JSON block for ### {row_id} must be an object")

        blocks[row_id] = payload
        idx += 1

    return blocks


def load_mutations(path: Path) -> tuple[MutationRow, ...]:
    """Load and validate all mutation rows from a markdown file.

    Raises MutationLoadError if structure, JSON, or schema validation fails.
    """
    if not path.is_file():
        raise MutationLoadError(f"Mutation file not found: {path}")

    lines = path.read_text(encoding="utf-8").splitlines()
    table_rows = _parse_summary_table(lines)
    json_blocks = _parse_json_blocks(lines)

    table_ids = {row["id"] for row in table_rows}
    block_ids = set(json_blocks.keys())

    missing_blocks = sorted(table_ids - block_ids)
    if missing_blocks:
        raise MutationLoadError(f"Missing ### <ID> JSON block(s) for: {', '.join(missing_blocks)}")

    orphan_blocks = sorted(block_ids - table_ids)
    if orphan_blocks:
        joined = ", ".join(orphan_blocks)
        raise MutationLoadError(f"Orphan ### <ID> JSON block(s) not in table: {joined}")

    parsed_rows: list[MutationRow] = []
    for entry in table_rows:
        row_id = entry["id"]
        block = json_blocks[row_id]
        merged = {
            **entry,
            "scenario": block.get("scenario"),
            "plan": block.get("plan"),
            "guard": block.get("guard"),
        }
        try:
            row = MutationRow.model_validate(merged)
        except ValidationError as exc:
            raise MutationLoadError(f"Validation failed for {row_id!r}: {exc}") from exc

        FakeEvidence(row.scenario)
        parsed_rows.append(row)

    known_ids = {row.id for row in parsed_rows}
    for row in parsed_rows:
        if row.retry_of is not None and row.retry_of not in known_ids:
            raise MutationLoadError(f"Row {row.id!r} references unknown retry_of={row.retry_of!r}")

    return tuple(parsed_rows)


def split_by_origin(
    rows: tuple[MutationRow, ...] | list[MutationRow],
) -> tuple[tuple[MutationRow, ...], tuple[MutationRow, ...]]:
    """Return (designed_rows, recorded_rows) so both origins are reported separately."""
    designed = tuple(r for r in rows if r.origin == "designed")
    recorded = tuple(r for r in rows if r.origin == "recorded")
    return designed, recorded
