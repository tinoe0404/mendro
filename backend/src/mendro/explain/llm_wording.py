"""Optional local AI wording helper with deterministic grounding checks (Phase T8-4).

Note: grounding checks cannot catch every invented claim. The fixed template
from build_template_explanation() is always the official explanation and the
only text sent in alerts. Model wording is off by default, stored separately
in ai_summary, and labelled "AI-written".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from mendro.config.settings import ExplainSettings, LLMSettings
from mendro.explain.reason_codes import REVERSIBLE_OPERATIONS, get_operation_name
from mendro.explain.record import IncidentRecord, OutcomeKey
from mendro.explain.templates import (
    ExplanationResult,
    build_template_explanation,
)
from mendro.models.enums import FaultType, Operation, ReasonCode, Verdict
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import OllamaTransport
from mendro.planners.resource_gate import ResourceGate

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_SNAKE_CASE_RE = re.compile(r"\b[a-z]+_[a-z]+\b")
_URL_RE = re.compile(r"https?://", re.IGNORECASE)
_RAW_TOKENS: frozenset[str] = frozenset(
    {*(code.value for code in ReasonCode), *(v.value for v in Verdict)}
)

_PARAPHRASE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class GroundingCheck:
    """Result of deterministic grounding verification on candidate AI text."""

    passed: bool
    reason: str


@dataclass(frozen=True)
class AllowedFacts:
    """Allowlisted structured facts extracted from an IncidentRecord."""

    outcome_key: OutcomeKey
    operation: Operation | None
    operation_name: str | None
    allowed_numbers: frozenset[str]
    reason_codes: tuple[ReasonCode, ...]

    @classmethod
    def from_record(cls, record: IncidentRecord) -> AllowedFacts:
        numbers: set[str] = set()
        for sample in (record.before_sample, record.after_sample):
            if sample is None:
                continue
            values: tuple[float, ...]
            if record.fault_type in {FaultType.DISK_TEMP_FILES, FaultType.DISK_LOGS}:
                values = (sample.disk_pct,)
            elif record.fault_type is FaultType.MEMORY_LEAK:
                values = (sample.ram_pct,)
            else:
                values = (sample.cpu_pct, sample.ram_pct, sample.disk_pct)
            for value in values:
                rounded = round(float(value), 1)
                numbers.add(f"{rounded:.1f}")
                if rounded.is_integer():
                    numbers.add(str(int(rounded)))

        reason_codes: list[ReasonCode] = []
        if record.outcome_key == "not_run" and record.guard_reason_code is not None:
            reason_codes.append(record.guard_reason_code)
        if record.outcome_key == "no_plan" and record.resources_insufficient:
            reason_codes.append(ReasonCode.RESOURCES_INSUFFICIENT)
        if record.decision is not None:
            for result in record.decision.results:
                rc = result.reason_code
                if rc is not ReasonCode.OK and rc not in reason_codes:
                    reason_codes.append(rc)

        operation = record.plan.operation if record.plan is not None else None
        return cls(
            outcome_key=record.outcome_key,
            operation=operation,
            operation_name=get_operation_name(operation) if operation is not None else None,
            allowed_numbers=frozenset(numbers),
            reason_codes=tuple(reason_codes),
        )


def _check_polarity(lower: str, facts: AllowedFacts) -> GroundingCheck | None:
    key = facts.outcome_key
    if key in {"APPROVE", "fixed"}:
        for word in ("blocked", "stopped", "deferred", "held", "did not run", "failed"):
            if word in lower:
                return GroundingCheck(False, f"polarity flip: unexpected {word!r}")
    elif key == "BLOCK":
        if not any(w in lower for w in ("blocked", "stopped", "did not run", "refused")):
            return GroundingCheck(False, "polarity missing refusal wording for BLOCK")
        if any(w in lower for w in ("approved", "fixed", "succeeded")):
            return GroundingCheck(False, "polarity flip: approval wording on BLOCK")
    elif key == "DEFER":
        if not any(w in lower for w in ("deferred", "held", "waiting", "did not run")):
            return GroundingCheck(False, "polarity missing hold wording for DEFER")
        if any(w in lower for w in ("approved", "fixed")):
            return GroundingCheck(False, "polarity flip: approval wording on DEFER")
    elif key == "not_run":
        if not any(w in lower for w in ("did not run", "refused")):
            return GroundingCheck(False, "polarity missing refusal wording for not_run")
        if any(w in lower for w in ("fixed", "succeeded")):
            return GroundingCheck(False, "polarity flip: success wording on not_run")
    elif key == "fix_failed":
        if not any(w in lower for w in ("did not clear", "failed")):
            return GroundingCheck(False, "polarity missing failure wording for fix_failed")
        if "check" not in lower:
            return GroundingCheck(False, "fix_failed must ask owner to check")
        if "put things back" in lower:
            return GroundingCheck(False, "fix_failed must not claim rollback put things back")
    elif key == "rolled_back":
        if facts.operation not in REVERSIBLE_OPERATIONS:
            return GroundingCheck(False, "rolled_back is invalid for non-reversible action")
        if not any(w in lower for w in ("put", "rolled back", "undone", "reverted")):
            return GroundingCheck(False, "rolled_back missing undo wording")
    elif key == "undo_failed":
        if not any(w in lower for w in ("could not undo", "urgent", "check", "manual")):
            return GroundingCheck(False, "undo_failed missing urgent attention wording")
        if "put things back" in lower:
            return GroundingCheck(False, "undo_failed must not claim undo succeeded")
    return None


def verify_explanation_grounding(
    candidate: str,
    facts: AllowedFacts,
    *,
    max_chars: int = 600,
) -> GroundingCheck:
    """Verify candidate AI wording against allowlisted facts."""
    text = candidate.strip()
    if len(text) < 10 or len(text) > max_chars:
        return GroundingCheck(False, "length out of bounds")
    if "```" in text or _URL_RE.search(text) or any(ord(ch) < 32 and ch != "\n" for ch in text):
        return GroundingCheck(False, "disallowed formatting or control characters")

    for num in _NUMBER_RE.findall(text):
        if num not in facts.allowed_numbers:
            return GroundingCheck(False, f"invented number {num!r}")

    if _SNAKE_CASE_RE.search(text):
        return GroundingCheck(False, "snake_case identifier leaked")
    for token in _RAW_TOKENS:
        if re.search(rf"\b{re.escape(token)}\b", text):
            return GroundingCheck(False, f"raw enum token {token!r} leaked")

    lower = text.lower()
    for op in Operation:
        op_name = get_operation_name(op)
        if op_name.lower() in lower and op is not facts.operation:
            return GroundingCheck(False, f"wrong action name {op_name!r}")

    polarity_failure = _check_polarity(lower, facts)
    if polarity_failure is not None:
        return polarity_failure

    return GroundingCheck(True, "ok")


def build_explanation(
    record: IncidentRecord,
    *,
    explain_settings: ExplainSettings | None = None,
    llm_settings: LLMSettings | None = None,
    transport: OllamaTransport | None = None,
    resource_gate: ResourceGate | None = None,
    flag_provider: LLMFlagProvider | None = None,
) -> ExplanationResult:
    """Build the official template explanation and optionally attach AI wording.

    The returned `text` field is always the deterministic template. Optional AI
    wording is placed only in `ai_summary` with `ai_label="AI-written"`.
    """
    base = build_template_explanation(record)
    cfg = explain_settings if explain_settings is not None else ExplainSettings()
    if not cfg.llm_wording_enabled:
        return base.model_copy(update={"ai_fallback_reason": "disabled"})
    if transport is None or llm_settings is None:
        return base.model_copy(update={"ai_fallback_reason": "disabled"})

    if resource_gate is not None:
        gate_result = resource_gate.check()
        if not gate_result.allowed:
            return base.model_copy(update={"ai_fallback_reason": "resources_insufficient"})

    facts = AllowedFacts.from_record(record)
    prompt = (
        "Rewrite this computer status note in plain, calm English without adding "
        "new facts, numbers, causes, or advice:\n"
        f"{base.text}"
    )

    flags = flag_provider if flag_provider is not None else LLMFlagProvider()
    try:
        with flags.active():
            generated = transport.generate(
                prompt=prompt,
                json_schema=_PARAPHRASE_SCHEMA,
                model_tag=llm_settings.model_tag,
                max_tokens=llm_settings.max_tokens,
                keep_alive=0,
            )
    except TimeoutError:
        return base.model_copy(update={"ai_fallback_reason": "timeout"})
    except Exception:
        return base.model_copy(update={"ai_fallback_reason": "error"})

    candidate = generated.raw_text.strip()
    check = verify_explanation_grounding(candidate, facts, max_chars=cfg.max_ai_summary_chars)
    if not check.passed:
        return base.model_copy(update={"ai_fallback_reason": "grounding_failed"})

    return base.model_copy(
        update={
            "ai_summary": candidate,
            "ai_label": "AI-written",
            "ai_fallback_reason": None,
        }
    )
