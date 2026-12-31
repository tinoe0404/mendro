"""Single-source plain-language wording loader for reason codes, outcomes, and undo steps."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from mendro.models.enums import FaultType, Operation, ReasonCode

WORDING_PATH: Path = Path(__file__).with_name("wording.json")

OUTCOME_KEYS: tuple[str, ...] = (
    "APPROVE",
    "BLOCK",
    "DEFER",
    "no_plan",
    "not_run",
    "fixed",
    "fix_failed",
    "rolled_back",
    "undo_failed",
)

REVERSIBLE_OPERATIONS: frozenset[Operation] = frozenset(
    {
        Operation.CLEAR_TEMP,
        Operation.ROTATE_LOGS,
        Operation.ROLLBACK_CONFIG,
    }
)


class WordingError(ValueError):
    """Raised when wording.json is missing, malformed, or out of sync with enums."""


@dataclass(frozen=True)
class ReasonCodeWording:
    """Owner-facing and technical text for a single ReasonCode."""

    owner: str
    technical: str


@dataclass(frozen=True)
class OutcomeWording:
    """Owner-facing text, optional follow-up, and urgency flag for an outcome key."""

    owner: str
    urgent: bool
    follow_up: str | None = None


@dataclass(frozen=True)
class WordingTable:
    """Validated wording table loaded from wording.json."""

    reason_codes: dict[ReasonCode, ReasonCodeWording]
    outcomes: dict[str, OutcomeWording]
    undo_sentences: dict[Operation, str]
    fault_sentences: dict[FaultType, str]
    operation_names: dict[Operation, str]


def _require_mapping(data: Any, section: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise WordingError(f"Expected object for section '{section}' in wording.json")
    return data


def _require_non_empty_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WordingError(f"Expected non-empty string for '{label}' in wording.json")
    return value


def _parse_reason_codes(raw_section: Any) -> dict[ReasonCode, ReasonCodeWording]:
    mapping = _require_mapping(raw_section, "reason_codes")
    expected_keys = {code.value for code in ReasonCode}
    actual_keys = set(mapping.keys())
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise WordingError(
            f"Section 'reason_codes' key mismatch (missing={missing}, extra={extra})"
        )

    parsed: dict[ReasonCode, ReasonCodeWording] = {}
    for code in ReasonCode:
        entry = _require_mapping(mapping[code.value], f"reason_codes.{code.value}")
        owner = _require_non_empty_str(entry.get("owner"), f"reason_codes.{code.value}.owner")
        technical = _require_non_empty_str(
            entry.get("technical"), f"reason_codes.{code.value}.technical"
        )
        parsed[code] = ReasonCodeWording(owner=owner, technical=technical)
    return parsed


def _parse_outcomes(raw_section: Any) -> dict[str, OutcomeWording]:
    mapping = _require_mapping(raw_section, "outcomes")
    expected_keys = set(OUTCOME_KEYS)
    actual_keys = set(mapping.keys())
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise WordingError(f"Section 'outcomes' key mismatch (missing={missing}, extra={extra})")

    parsed: dict[str, OutcomeWording] = {}
    for key in OUTCOME_KEYS:
        entry = _require_mapping(mapping[key], f"outcomes.{key}")
        owner = _require_non_empty_str(entry.get("owner"), f"outcomes.{key}.owner")
        urgent = entry.get("urgent")
        if not isinstance(urgent, bool):
            raise WordingError(f"Expected boolean for 'outcomes.{key}.urgent' in wording.json")
        follow_up = entry.get("follow_up")
        if follow_up is not None:
            follow_up = _require_non_empty_str(follow_up, f"outcomes.{key}.follow_up")
        parsed[key] = OutcomeWording(owner=owner, urgent=urgent, follow_up=follow_up)
    return parsed


def _parse_undo_sentences(raw_section: Any) -> dict[Operation, str]:
    mapping = _require_mapping(raw_section, "undo_sentences")
    expected_keys = {op.value for op in REVERSIBLE_OPERATIONS}
    actual_keys = set(mapping.keys())
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise WordingError(
            f"Section 'undo_sentences' key mismatch (missing={missing}, extra={extra})"
        )

    parsed: dict[Operation, str] = {}
    for op in REVERSIBLE_OPERATIONS:
        parsed[op] = _require_non_empty_str(mapping[op.value], f"undo_sentences.{op.value}")
    return parsed


def _parse_fault_sentences(raw_section: Any) -> dict[FaultType, str]:
    mapping = _require_mapping(raw_section, "fault_sentences")
    expected_keys = {ft.value for ft in FaultType}
    actual_keys = set(mapping.keys())
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise WordingError(
            f"Section 'fault_sentences' key mismatch (missing={missing}, extra={extra})"
        )

    return {
        ft: _require_non_empty_str(mapping[ft.value], f"fault_sentences.{ft.value}")
        for ft in FaultType
    }


def _parse_operation_names(raw_section: Any) -> dict[Operation, str]:
    mapping = _require_mapping(raw_section, "operation_names")
    expected_keys = {op.value for op in Operation}
    actual_keys = set(mapping.keys())
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        raise WordingError(
            f"Section 'operation_names' key mismatch (missing={missing}, extra={extra})"
        )

    return {
        op: _require_non_empty_str(mapping[op.value], f"operation_names.{op.value}")
        for op in Operation
    }


def load_wording(path: Path = WORDING_PATH) -> WordingTable:
    """Load and validate wording.json against enums and outcome rules.

    Raises:
        WordingError: If the file cannot be read, is invalid JSON, or fails schema checks.
    """
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise WordingError(f"Failed to read wording file {path}: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise WordingError(f"Invalid JSON in wording file {path}: {exc}") from exc

    root = _require_mapping(data, "root")
    return WordingTable(
        reason_codes=_parse_reason_codes(root.get("reason_codes")),
        outcomes=_parse_outcomes(root.get("outcomes")),
        undo_sentences=_parse_undo_sentences(root.get("undo_sentences")),
        fault_sentences=_parse_fault_sentences(root.get("fault_sentences")),
        operation_names=_parse_operation_names(root.get("operation_names")),
    )


@lru_cache(maxsize=1)
def _default_table() -> WordingTable:
    return load_wording(WORDING_PATH)


def get_reason_wording(code: ReasonCode) -> ReasonCodeWording:
    """Return owner and technical wording for a ReasonCode."""
    return _default_table().reason_codes[code]


def get_outcome_wording(outcome_key: str) -> OutcomeWording:
    """Return owner wording and urgency flag for an outcome key."""
    return _default_table().outcomes[outcome_key]


def get_undo_sentence(operation: Operation) -> str:
    """Return the undo sentence for a reversible file/config operation.

    Raises:
        KeyError: For non-reversible restart operations (restart_application, restart_service).
    """
    return _default_table().undo_sentences[operation]


def get_fault_sentence(fault_type: FaultType) -> str:
    """Return the owner-facing sentence for a FaultType."""
    return _default_table().fault_sentences[fault_type]


def get_operation_name(operation: Operation) -> str:
    """Return the owner-facing name for an Operation."""
    return _default_table().operation_names[operation]
