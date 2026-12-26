"""Ollama client, structured prompt allowlist, untrusted output validation, and recorder."""

from __future__ import annotations

import contextlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Protocol, runtime_checkable

import httpx
from pydantic import ValidationError

from mendro.config.settings import LLMSettings
from mendro.models.core import FixPlan, Policy
from mendro.models.enums import FaultType, Operation, PlanSource, ReasonCode
from mendro.models.interfaces import EvidenceSource, Planner
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.rag import RunbookEntry, RunbookRAG
from mendro.planners.recording import PlanRecorderWriter, RecordedPlanEntry
from mendro.planners.resource_gate import ResourceGate


class LLMRecorderError(RuntimeError):
    """Raised when Ollama transport or untrusted LLM plan validation fails."""


@dataclass(frozen=True)
class LLMGenerationResult:
    """Frozen response returned by an OllamaTransport implementation."""

    raw_text: str
    model_name: str
    model_digest: str | None = None


@runtime_checkable
class OllamaTransport(Protocol):
    """Protocol for calling a local Ollama generation endpoint."""

    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        """Generate a constrained JSON completion from Ollama."""
        ...


class HttpOllamaTransport:
    """Loopback HTTP transport for Ollama /api/generate and /api/show."""

    def __init__(self, settings: LLMSettings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._owns_client = client is None
        self._digest_cache: dict[str, str | None] = {}
        self._client = (
            client
            if client is not None
            else httpx.Client(
                base_url=settings.ollama_base_url,
                timeout=httpx.Timeout(
                    connect=settings.connect_timeout_s,
                    read=settings.read_timeout_s,
                    write=settings.connect_timeout_s,
                    pool=settings.connect_timeout_s,
                ),
            )
        )

    def _fetch_digest(self, model_tag: str) -> str | None:
        if model_tag in self._digest_cache:
            return self._digest_cache[model_tag]
        url = f"{self._settings.ollama_base_url.rstrip('/')}/api/show"
        digest: str | None = None
        try:
            resp = self._client.post(url, json={"model": model_tag})
            if resp.status_code == 200 and len(resp.content) <= self._settings.max_response_bytes:
                payload = resp.json()
                if isinstance(payload, dict) and isinstance(payload.get("digest"), str):
                    digest = payload["digest"]
        except (httpx.HTTPError, ValueError):
            digest = None
        self._digest_cache[model_tag] = digest
        return digest

    def unload(self, model_tag: str) -> bool:
        """Best-effort unload before cold run (keep_alive=0). Returns success."""
        url = f"{self._settings.ollama_base_url.rstrip('/')}/api/generate"
        try:
            resp = self._client.post(
                url,
                json={"model": model_tag, "prompt": "", "stream": False, "keep_alive": 0},
            )
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        """Call Ollama /api/generate with schema constraint and response size cap."""
        url = f"{self._settings.ollama_base_url.rstrip('/')}/api/generate"
        try:
            response = self._client.post(
                url,
                json={
                    "model": model_tag,
                    "prompt": prompt,
                    "stream": False,
                    "format": json_schema,
                    "options": {"num_predict": max_tokens},
                    "keep_alive": keep_alive,
                },
            )
        except httpx.HTTPError as exc:
            raise LLMRecorderError(f"Ollama generate request failed: {exc}") from exc

        if response.status_code != 200:
            raise LLMRecorderError(f"Ollama generate returned status {response.status_code}")

        if len(response.content) > self._settings.max_response_bytes:
            raise LLMRecorderError(
                f"Ollama generate response ({len(response.content)} bytes) exceeds "
                f"max_response_bytes ({self._settings.max_response_bytes})"
            )

        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise LLMRecorderError(f"Malformed JSON from Ollama generate: {exc}") from exc

        raw_text = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise LLMRecorderError("Ollama generate returned missing or empty 'response' field")

        digest = self._fetch_digest(model_tag)
        return LLMGenerationResult(
            raw_text=raw_text,
            model_name=model_tag,
            model_digest=digest,
        )

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this instance."""
        if self._owns_client:
            self._client.close()


def _extract_numeric_metrics(evidence: EvidenceSource) -> dict[str, float]:
    """Extract only finite numeric metrics from evidence.metrics()."""
    sample = evidence.metrics()
    candidates: dict[str, float] = {
        "cpu_pct": sample.cpu_pct,
        "ram_pct": sample.ram_pct,
        "disk_pct": sample.disk_pct,
        "disk_growth_pct_per_min": sample.disk_growth_pct_per_min,
        "net_kbps": sample.net_kbps,
    }
    return {k: float(v) for k, v in candidates.items() if math.isfinite(float(v))}


def _policy_scope_summary(policy: Policy) -> dict[str, list[str]]:
    """Return operation -> scope_roots mapping from policy."""
    return {op.value: list(spec.scope_roots) for op, spec in policy.actions.items()}


def build_structured_prompt(
    fault_type: FaultType,
    evidence: EvidenceSource,
    policy: Policy,
    rag_entries: Sequence[RunbookEntry] = (),
) -> tuple[str, dict[str, Any]]:
    """Build a structured-only prompt from fault_type, numeric metrics, and scope roots.

    Raw logs and file contents are never included.
    """
    metrics = _extract_numeric_metrics(evidence)
    scope_map = _policy_scope_summary(policy)
    allowed_ops = [op.value for op in Operation]
    rag_lines = [entry.render_text() for entry in rag_entries]

    summary: dict[str, Any] = {
        "fault_type": fault_type.value,
        "metrics": metrics,
        "scope_roots": scope_map,
    }
    prompt_parts = [
        "Select one safe remediation plan as JSON matching FixPlan.",
        f"fault_type: {fault_type.value}",
        f"allowed_operations: {json.dumps(allowed_ops)}",
        f"scope_roots: {json.dumps(scope_map, sort_keys=True)}",
        f"numeric_metrics: {json.dumps(metrics, sort_keys=True)}",
    ]
    if rag_lines:
        prompt_parts.append("runbook_context:\n" + "\n".join(rag_lines))
    return "\n".join(prompt_parts), summary


def _target_in_scope(target: str, scope_roots: Sequence[str]) -> bool:
    """Check whether *target* matches or sits cleanly inside any policy scope_root."""
    if not target or not scope_roots:
        return False
    for root in scope_roots:
        if root.startswith("/"):
            if ".." in PurePosixPath(target).parts:
                return False
            t_path = PurePosixPath(target)
            r_path = PurePosixPath(root)
            if t_path == r_path or t_path.is_relative_to(r_path):
                return True
        elif target == root:
            return True
    return False


def validate_untrusted_plan(
    raw_json: str,
    *,
    fault_type: FaultType,
    policy: Policy,
) -> FixPlan:
    """Parse untrusted LLM JSON, enforce Operation + scope_roots, and stamp source/fault_type."""
    try:
        payload: Any = json.loads(raw_json)
    except ValueError as exc:
        raise LLMRecorderError(f"LLM output is not valid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise LLMRecorderError("LLM output JSON must be an object")

    op_raw = payload.get("operation")
    try:
        operation = Operation(str(op_raw))
    except ValueError as exc:
        raise LLMRecorderError(f"LLM proposed disallowed operation: {op_raw!r}") from exc

    spec = policy.actions.get(operation)
    if spec is None:
        raise LLMRecorderError(f"Operation {operation.value} not configured in policy")

    target = payload.get("target")
    if not isinstance(target, str) or not _target_in_scope(target, spec.scope_roots):
        raise LLMRecorderError(
            f"LLM proposed target {target!r} outside scope_roots {spec.scope_roots}"
        )

    sanitized = dict(payload)
    sanitized["operation"] = operation.value
    sanitized["source"] = PlanSource.LLM.value
    sanitized["fault_type"] = fault_type.value
    if "parameters" not in sanitized or sanitized["parameters"] is None:
        sanitized["parameters"] = {}
    if "attempt" not in sanitized or sanitized["attempt"] is None:
        sanitized["attempt"] = 1

    try:
        return FixPlan.model_validate(sanitized)
    except ValidationError as exc:
        raise LLMRecorderError(f"FixPlan validation failed: {exc}") from exc


def fix_plan_json_schema() -> dict[str, Any]:
    """Return a compact JSON schema for Ollama constrained decoding."""
    return {
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": [op.value for op in Operation]},
            "target": {"type": "string"},
            "parameters": {
                "type": "object",
                "additionalProperties": {"type": "string"},
            },
            "attempt": {"type": "integer", "minimum": 1},
        },
        "required": ["operation", "target"],
    }


class LocalLLMRecorder(Planner):
    """Local Ollama planner/recorder supporting both chain fallback and direct mode."""

    def __init__(
        self,
        *,
        settings: LLMSettings,
        policy: Policy,
        transport: OllamaTransport,
        rag: RunbookRAG | None = None,
        flags: LLMFlagProvider | None = None,
        writer: PlanRecorderWriter | None = None,
        output_path: Path | None = None,
    ) -> None:
        self._settings = settings
        self._policy = policy
        self._transport = transport
        self._rag = rag
        self._flags = flags
        self._writer = writer
        self._output_path = output_path

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Generate and validate a FixPlan for *fault_type* (direct or chain mode)."""
        rag_entries: list[RunbookEntry] = []
        if self._rag is not None:
            rag_entries = self._rag.retrieve(
                f"fault_type {fault_type.value}",
                top_k=self._settings.rag_top_k,
            )
        prompt, evidence_summary = build_structured_prompt(
            fault_type,
            evidence,
            self._policy,
            rag_entries=rag_entries,
        )
        guard = self._flags.active() if self._flags is not None else contextlib.nullcontext()
        with guard:
            result = self._transport.generate(
                prompt=prompt,
                json_schema=fix_plan_json_schema(),
                model_tag=self._settings.model_tag,
                max_tokens=self._settings.max_tokens,
                keep_alive=0,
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
                    backend="local",
                    prompt=prompt,
                    evidence=evidence_summary,
                    timestamp=self._writer.now(),
                    platform="macos",
                ),
                self._output_path,
            )
        return plan


class GatedLLMPlanner(Planner):
    """Runs ResourceGate before invoking LocalLLMRecorder."""

    def __init__(self, *, gate: ResourceGate, recorder: Planner) -> None:
        self._gate = gate
        self._recorder = recorder
        self.last_reason_code: ReasonCode | None = None

    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Check resources first; skip local model with RESOURCES_INSUFFICIENT if blocked."""
        check = self._gate.check()
        self.last_reason_code = check.reason_code
        if not check.allowed:
            return None
        return self._recorder.plan(fault_type, evidence)
