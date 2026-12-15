"""Direct-mode smoke recording runner for T4 evaluation plan generation."""

from __future__ import annotations

import argparse
from pathlib import Path

from mendro.config.loader import load_policy
from mendro.config.settings import LLMSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import Clock, SystemClock
from mendro.models.core import FixPlan, Policy
from mendro.models.enums import FaultType
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import HttpOllamaTransport, LocalLLMRecorder, OllamaTransport
from mendro.planners.rag import (
    EmbeddingTransport,
    OllamaEmbeddingTransport,
    RunbookRAG,
    load_runbooks,
)
from mendro.planners.recording import PlanRecorderWriter


def _scenario_for_fault(fault_type: FaultType) -> FakeEvidence:
    metrics_by_fault: dict[FaultType, dict[str, float | bool]] = {
        FaultType.DISK_TEMP_FILES: {
            "timestamp": 1000.0,
            "cpu_pct": 18.0,
            "ram_pct": 42.0,
            "disk_pct": 94.5,
            "disk_growth_pct_per_min": 2.4,
            "net_kbps": 8.0,
            "during_incident": True,
            "llm_running": False,
        },
        FaultType.DISK_LOGS: {
            "timestamp": 1001.0,
            "cpu_pct": 22.0,
            "ram_pct": 45.0,
            "disk_pct": 92.0,
            "disk_growth_pct_per_min": 0.9,
            "net_kbps": 5.0,
            "during_incident": True,
            "llm_running": False,
        },
        FaultType.MEMORY_LEAK: {
            "timestamp": 1002.0,
            "cpu_pct": 28.0,
            "ram_pct": 91.5,
            "disk_pct": 52.0,
            "disk_growth_pct_per_min": 0.0,
            "net_kbps": 12.0,
            "during_incident": True,
            "llm_running": False,
        },
        FaultType.SERVICE_DOWN: {
            "timestamp": 1003.0,
            "cpu_pct": 12.0,
            "ram_pct": 38.0,
            "disk_pct": 50.0,
            "disk_growth_pct_per_min": 0.0,
            "net_kbps": 1.0,
            "during_incident": True,
            "llm_running": False,
        },
        FaultType.CONFIG_ERROR: {
            "timestamp": 1004.0,
            "cpu_pct": 93.0,
            "ram_pct": 44.0,
            "disk_pct": 51.0,
            "disk_growth_pct_per_min": 0.0,
            "net_kbps": 4.0,
            "during_incident": True,
            "llm_running": False,
        },
        FaultType.UNKNOWN: {
            "timestamp": 1005.0,
            "cpu_pct": 35.0,
            "ram_pct": 48.0,
            "disk_pct": 93.0,
            "disk_growth_pct_per_min": 1.8,
            "net_kbps": 6.0,
            "during_incident": True,
            "llm_running": False,
        },
    }
    return FakeEvidence({"metrics": metrics_by_fault[fault_type]})


def run_smoke_recording(
    *,
    output_path: Path,
    rag_db_path: Path,
    policy: Policy | None = None,
    settings: LLMSettings | None = None,
    ollama_transport: OllamaTransport | None = None,
    embed_transport: EmbeddingTransport | None = None,
    clock: Clock | None = None,
) -> list[FixPlan]:
    """Run direct-mode LLM recording across all FaultType values and save to JSONL."""
    cfg = settings if settings is not None else LLMSettings()
    pol = policy if policy is not None else load_policy()
    clk = clock if clock is not None else SystemClock()
    emb = embed_transport if embed_transport is not None else OllamaEmbeddingTransport(cfg)
    oll = ollama_transport if ollama_transport is not None else HttpOllamaTransport(cfg)

    rag = RunbookRAG(
        entries=load_runbooks(),
        db_path=rag_db_path,
        transport=emb,
        settings=cfg,
    )
    flags = LLMFlagProvider()
    writer = PlanRecorderWriter(clock=clk)
    recorder = LocalLLMRecorder(
        settings=cfg,
        policy=pol,
        transport=oll,
        rag=rag,
        flags=flags,
        writer=writer,
        output_path=output_path,
    )

    plans: list[FixPlan] = []
    for fault_type in FaultType:
        plan = recorder.plan(fault_type, _scenario_for_fault(fault_type))
        if plan is not None:
            plans.append(plan)
    return plans


def main(argv: list[str] | None = None) -> int:  # pragma: no cover
    """CLI entrypoint to generate evaluation/recorded_plans/mac_smoke.jsonl."""
    parser = argparse.ArgumentParser(description="Run T4 live Mac LLM smoke recording.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluation/recorded_plans/mac_smoke.jsonl"),
        help="Destination JSONL path for recorded plans.",
    )
    parser.add_argument(
        "--rag-db",
        type=Path,
        default=Path(".local/runbook_rag.db"),
        help="SQLite path for runbook embeddings.",
    )
    args = parser.parse_args(argv)
    if args.output.exists():
        args.output.unlink()
    sidecar = args.output.with_suffix(".prompts.jsonl")
    if sidecar.exists():
        sidecar.unlink()

    plans = run_smoke_recording(output_path=args.output, rag_db_path=args.rag_db)
    print(f"Recorded {len(plans)} plans to {args.output}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
