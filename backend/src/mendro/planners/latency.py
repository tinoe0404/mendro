"""H4 LLM latency probe (record-only).

Runs in-process with a collector service (shared LLMFlagProvider) so llm_running
appears in stored samples. Never executes plans, never touches verifier.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from statistics import median
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from mendro.config.loader import load_policy
from mendro.config.settings import LLMSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.core import Policy
from mendro.models.enums import FaultType
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import (
    HttpOllamaTransport,
    OllamaTransport,
    build_structured_prompt,
    fix_plan_json_schema,
    validate_untrusted_plan,
)
from mendro.planners.resource_gate import ResourceGate, ResourceProbe

ALLOWED_OUTPUT_ROOT = Path("evaluation/v3")


class LatencyRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str  # "cold" | "warm"
    model_tag: str
    model_digest: str | None = None
    prompt_ms: float
    gate_ms: float
    inference_ms: float
    validate_ms: float
    total_ms: float
    accepted: bool
    rejected_reason: str | None = None
    timed_out: bool = False
    llm_running_during_run: bool = False


class LatencyProbeResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    model_tag: str
    runs: list[LatencyRun]
    summary: dict[str, Any]


class _ClockLike(Protocol):
    def now(self) -> float: ...


def _is_timeout(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return True
    msg = str(exc).lower()
    return "timeout" in msg or "timed out" in msg


def _probe_evidence() -> FakeEvidence:
    # Fixed no-fault-ish scenario used only for latency probing (no execution).
    return FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 10.0,
                "ram_pct": 20.0,
                "disk_pct": 95.0,
                "disk_growth_pct_per_min": 3.0,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            }
        }
    )


def _run_once(
    *,
    kind: str,
    model_tag: str,
    policy: Policy,
    llm_flags: LLMFlagProvider,
    transport: OllamaTransport,
    resource_probe: ResourceProbe,
    settings: LLMSettings,
) -> LatencyRun:
    t_total = time.perf_counter()
    llm_running_during_run = False
    timed_out = False
    accepted = False
    rejected_reason: str | None = None
    model_digest: str | None = None
    prompt_ms = gate_ms = inference_ms = validate_ms = 0.0

    try:
        t0 = time.perf_counter()
        gate = ResourceGate(settings, resource_probe).check()
        gate_ms = (time.perf_counter() - t0) * 1000
        if not gate.allowed:
            return LatencyRun(
                kind=kind,
                model_tag=model_tag,
                model_digest=None,
                prompt_ms=prompt_ms,
                gate_ms=round(gate_ms, 3),
                inference_ms=0.0,
                validate_ms=0.0,
                total_ms=round((time.perf_counter() - t_total) * 1000, 3),
                accepted=False,
                rejected_reason=f"gate_refused:{gate.reason_code}",
                timed_out=False,
                llm_running_during_run=False,
            )

        t1 = time.perf_counter()
        prompt, _summary = build_structured_prompt(
            FaultType.DISK_TEMP_FILES,
            _probe_evidence(),
            policy,
            rag_entries=[],
        )
        prompt_ms = (time.perf_counter() - t1) * 1000

        t2 = time.perf_counter()
        with llm_flags.active():
            llm_running_during_run = llm_flags.llm_running()
            result = transport.generate(
                prompt=prompt,
                json_schema=fix_plan_json_schema(),
                model_tag=model_tag,
                max_tokens=settings.max_tokens,
                keep_alive=0,
            )
        inference_ms = (time.perf_counter() - t2) * 1000
        model_digest = result.model_digest

        t3 = time.perf_counter()
        validate_untrusted_plan(
            result.raw_text, fault_type=FaultType.DISK_TEMP_FILES, policy=policy
        )
        validate_ms = (time.perf_counter() - t3) * 1000
        accepted = True
    except Exception as exc:  # noqa: BLE001 - probe must record failures
        timed_out = _is_timeout(exc)
        rejected_reason = f"timeout:{exc}" if timed_out else f"error:{exc}"
        if prompt_ms == 0.0 and gate_ms > 0.0:
            pass
    finally:
        total_ms = (time.perf_counter() - t_total) * 1000

    return LatencyRun(
        kind=kind,
        model_tag=model_tag,
        model_digest=model_digest,
        prompt_ms=round(prompt_ms, 3),
        gate_ms=round(gate_ms, 3),
        inference_ms=round(inference_ms, 3),
        validate_ms=round(validate_ms, 3),
        total_ms=round(total_ms, 3),
        accepted=accepted,
        rejected_reason=rejected_reason,
        timed_out=timed_out,
        llm_running_during_run=llm_running_during_run,
    )


def _summary(runs: list[LatencyRun], model_tag: str) -> dict[str, Any]:
    warm = [r for r in runs if r.kind == "warm"]
    warm_totals = [r.total_ms for r in warm]
    gate_refusals = [r for r in runs if (r.rejected_reason or "").startswith("gate_refused:")]
    timeouts = [r for r in runs if r.timed_out]
    warm_median = median(warm_totals) if warm_totals else None
    under_30s = warm_median is not None and warm_median < 30_000.0
    no_gate_refusals = len(gate_refusals) == 0
    no_timeouts = len(timeouts) == 0
    rule_7b = {
        "model_tag": model_tag,
        "median_warm_total_ms": warm_median,
        "median_warm_under_30s": under_30s,
        "no_gate_refusals": no_gate_refusals,
        "no_timeouts": no_timeouts,
        "passes_7b_rule": bool(under_30s and no_gate_refusals and no_timeouts),
        "note": (
            "Pre-committed rule: 7B if median warm total under 30 s with no gate refusals "
            "or timeouts. This line applies the rule; it does not choose for the developer."
        ),
    }
    return {
        "median_warm_total_ms": warm_median,
        "gate_refusals": len(gate_refusals),
        "timeouts": len(timeouts),
        "rule_7b": rule_7b,
    }


def run_latency_probe(
    *,
    model_tag: str,
    runs: int,
    policy: Policy,
    llm_flags: LLMFlagProvider,
    transport: OllamaTransport,
    resource_probe: ResourceProbe,
    settings: LLMSettings | None = None,
) -> LatencyProbeResult:
    if runs < 1:
        raise ValueError("runs must be >= 1")
    cfg = settings or LLMSettings()
    all_runs: list[LatencyRun] = []
    # one cold run reported separately, then N warm runs
    for i in range(runs + 1):
        kind = "cold" if i == 0 else "warm"
        all_runs.append(
            _run_once(
                kind=kind,
                model_tag=model_tag,
                policy=policy,
                llm_flags=llm_flags,
                transport=transport,
                resource_probe=resource_probe,
                settings=cfg,
            )
        )
    return LatencyProbeResult(
        model_tag=model_tag, runs=all_runs, summary=_summary(all_runs, model_tag)
    )


def _validate_output_path(path: Path) -> Path:
    resolved = path.resolve()
    cwd = Path.cwd().resolve()
    allowed = (cwd / ALLOWED_OUTPUT_ROOT).resolve()
    if not resolved.is_relative_to(allowed):
        raise ValueError(f"--output must be under {ALLOWED_OUTPUT_ROOT}")
    if resolved.suffix != ".jsonl":
        raise ValueError("--output must end with .jsonl")
    return resolved


def main(argv: list[str] | None = None) -> int:
    # full CLI in next concern
    parser = argparse.ArgumentParser(description="Run Mendro H4 LLM latency probe")
    parser.add_argument("--model-tag", required=True)
    parser.add_argument("--runs", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=None)
    parser.add_argument("--db-path", type=Path, default=Path(".local/h4_latency_probe.db"))
    parser.add_argument("--no-fault", action="store_true")
    args = parser.parse_args(argv)

    try:
        output = _validate_output_path(args.output)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
        return 2

    try:
        policy = load_policy(args.policy)
        llm_flags = LLMFlagProvider()
        probe_result = run_latency_probe(
            model_tag=args.model_tag,
            runs=args.runs,
            policy=policy,
            llm_flags=llm_flags,
            transport=HttpOllamaTransport(LLMSettings()),
            resource_probe=_resource_probe_default(),
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8") as fh:
            for run in probe_result.runs:
                fh.write(run.model_dump_json() + "\n")
            fh.write(json.dumps({"summary": probe_result.summary}, sort_keys=True) + "\n")
        print(probe_result.model_dump_json(indent=2), flush=True)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}), flush=True)
        return 1


def _resource_probe_default() -> ResourceProbe:
    from mendro.planners.live import SystemResourceProbe

    return SystemResourceProbe()


if __name__ == "__main__":
    raise SystemExit(main())
