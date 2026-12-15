"""Optional cloud LLM fallback (off by default, structured allowlist only)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from mendro.config.settings import LLMSettings
from mendro.models.core import FixPlan, Policy
from mendro.models.enums import FaultType, Operation
from mendro.models.interfaces import EvidenceSource, Planner
from mendro.planners.llm_recorder import (
    LLMGenerationResult,
    build_structured_prompt,
    validate_untrusted_plan,
)
from mendro.planners.recording import PlanRecorderWriter, RecordedPlanEntry


@runtime_checkable
class CloudTransport(Protocol):
    """Protocol for sending a structured allowlist payload to an optional cloud LLM."""

    def complete(self, *, payload: dict[str, Any], max_tokens: int) -> LLMGenerationResult:
        """Complete a structured-allowlist request and return raw JSON text."""
        ...


class CloudLLMRecorder(Planner):
    """Optional cloud fallback planner, disabled by default."""

    def __init__(
        self,
        *,
        settings: LLMSettings,
        policy: Policy,
        transport: CloudTransport,
        is_online: Callable[[], bool] | None = None,
        writer: PlanRecorderWriter | None = None,
        output_path: Path | None = None,
    ) -> None:
        self._settings = settings
        self._policy = policy
        self._transport = transport
        self._is_online = is_online if is_online is not None else (lambda: False)
        self._writer = writer
        self._output_path = output_path

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Return a validated FixPlan if cloud_enabled and online, else None."""
        if not self._settings.cloud_enabled or not self._is_online():
            return None

        _, summary = build_structured_prompt(fault_type, evidence, self._policy)
        allowlist_payload: dict[str, Any] = {
            "fault_type": summary["fault_type"],
            "numeric_metrics": summary["metrics"],
            "scope_roots": summary["scope_roots"],
            "allowed_operations": [op.value for op in Operation],
        }
        result = self._transport.complete(
            payload=allowlist_payload,
            max_tokens=self._settings.max_tokens,
        )
        plan = validate_untrusted_plan(
            result.raw_text,
            fault_type=fault_type,
            policy=self._policy,
        )
        if self._writer is not None and self._output_path is not None:
            self._writer.write_record(
                RecordedPlanEntry(
                    plan=plan,
                    model_name=result.model_name,
                    model_digest=result.model_digest,
                    backend="cloud",
                    prompt=json.dumps(allowlist_payload, separators=(",", ":"), sort_keys=True),
                    evidence=summary,
                    timestamp=self._writer.now(),
                    platform="macos",
                ),
                self._output_path,
            )
        return plan
