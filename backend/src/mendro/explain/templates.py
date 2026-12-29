"""Deterministic fixed-template explanation builder (Phase T8-3)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from mendro.explain.reason_codes import (
    get_outcome_wording,
    get_reason_wording,
    get_undo_sentence,
)
from mendro.explain.record import IncidentRecord
from mendro.models.enums import CheckStatus, FaultType, Operation, ReasonCode

# Not yet in wording.json: mirrored verbatim from frontend/src/lib/names.ts
# (FAULT_TYPE_NAMES[*].description and OPERATION_NAMES).
_FAULT_SENTENCES: dict[FaultType, str] = {
    FaultType.DISK_TEMP_FILES: "Temporary files and cache filled available disk storage.",
    FaultType.DISK_LOGS: "Service logs accumulated and consumed storage space.",
    FaultType.MEMORY_LEAK: "An application consumed memory without releasing it.",
    FaultType.SERVICE_DOWN: "A critical service or application process stopped running.",
    FaultType.CONFIG_ERROR: "A service failed due to an invalid setting.",
    FaultType.UNKNOWN: (
        "System readings showed anomalous behavior without an identified signature."
    ),
}

_OPERATION_NAMES: dict[Operation, str] = {
    Operation.CLEAR_TEMP: "Clean temporary files",
    Operation.ROTATE_LOGS: "Archive log files",
    Operation.RESTART_APPLICATION: "Restart application",
    Operation.RESTART_SERVICE: "Restart background service",
    Operation.ROLLBACK_CONFIG: "Restore previous configuration",
}


class ExplanationResult(BaseModel):
    """Official template explanation plus optional separately-labelled AI wording slot."""

    model_config = ConfigDict(frozen=True)

    text: str
    urgent: bool
    facts_hash: str
    ai_summary: str | None = None
    ai_label: Literal["AI-written"] | None = None
    ai_fallback_reason: str | None = "disabled"


def _collect_reason_codes(record: IncidentRecord) -> list[ReasonCode]:
    """Collect deduplicated reason codes relevant to the outcome in order."""
    seen: list[ReasonCode] = []

    def _add(code: ReasonCode) -> None:
        if code not in seen:
            seen.append(code)

    if record.outcome_key == "not_run" and record.guard_reason_code is not None:
        _add(record.guard_reason_code)

    if record.outcome_key == "no_plan" and record.resources_insufficient:
        _add(ReasonCode.RESOURCES_INSUFFICIENT)

    if record.decision is not None and record.outcome_key in {"BLOCK", "DEFER", "not_run"}:
        target_statuses: set[CheckStatus] = (
            {CheckStatus.FAIL}
            if record.outcome_key == "BLOCK"
            else {CheckStatus.FAIL, CheckStatus.UNKNOWN}
        )
        for result in record.decision.results:
            if result.status in target_statuses and result.reason_code is not ReasonCode.OK:
                _add(result.reason_code)

    return seen


def _metric_summary(record: IncidentRecord) -> str | None:
    """Format a short optional action/metric sentence when samples are present."""
    parts: list[str] = []
    if record.plan is not None:
        parts.append(f"Action: {_OPERATION_NAMES[record.plan.operation]}.")
    before = record.before_sample
    after = record.after_sample
    if before is not None and after is not None:
        if record.fault_type in {FaultType.DISK_TEMP_FILES, FaultType.DISK_LOGS}:
            parts.append(
                f"Disk usage changed from {before.disk_pct:.1f}% to {after.disk_pct:.1f}%."
            )
        elif record.fault_type is FaultType.MEMORY_LEAK:
            parts.append(
                f"Memory usage changed from {before.ram_pct:.1f}% to {after.ram_pct:.1f}%."
            )
    if not parts:
        return None
    return " ".join(parts)


def _canonical_facts_hash(record: IncidentRecord, reason_codes: list[ReasonCode]) -> str:
    """Compute a stable SHA-256 hash over the structured facts driving the explanation."""
    payload: dict[str, Any] = {
        "incident_id": record.incident_id,
        "machine_id": record.machine_id,
        "fault_type": record.fault_type.value,
        "outcome_key": record.outcome_key,
        "operation": record.plan.operation.value if record.plan is not None else None,
        "reason_codes": [code.value for code in reason_codes],
        "before_disk_pct": (
            round(record.before_sample.disk_pct, 1) if record.before_sample is not None else None
        ),
        "after_disk_pct": (
            round(record.after_sample.disk_pct, 1) if record.after_sample is not None else None
        ),
        "before_ram_pct": (
            round(record.before_sample.ram_pct, 1) if record.before_sample is not None else None
        ),
        "after_ram_pct": (
            round(record.after_sample.ram_pct, 1) if record.after_sample is not None else None
        ),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_template_explanation(record: IncidentRecord) -> ExplanationResult:
    """Build the deterministic official plain-language explanation for an incident.

    Reason sentences, undo sentences, and "Please check this computer." are never dropped.
    """
    outcome = get_outcome_wording(record.outcome_key)
    reason_codes = _collect_reason_codes(record)
    sentences: list[str] = [_FAULT_SENTENCES[record.fault_type]]

    if record.outcome_key == "rolled_back":
        if record.plan is None:
            raise ValueError("rolled_back requires a plan for a reversible action")
        sentences.append(outcome.owner)
        sentences.append(get_undo_sentence(record.plan.operation))
        if outcome.follow_up is not None:
            sentences.append(outcome.follow_up)
    else:
        sentences.append(outcome.owner)

    for code in reason_codes:
        sentences.append(get_reason_wording(code).owner)

    summary = _metric_summary(record)
    if summary is not None and record.outcome_key in {"APPROVE", "fixed", "fix_failed"}:
        sentences.append(summary)

    return ExplanationResult(
        text=" ".join(sentences),
        urgent=outcome.urgent,
        facts_hash=_canonical_facts_hash(record, reason_codes),
    )
