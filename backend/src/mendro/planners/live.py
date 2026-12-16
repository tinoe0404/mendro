"""Live V3 planning command (H3).

Reads fresh evidence through LinuxEvidenceSource (no collector memory/state),
feeds trackers via LiveTrackerFeed, and runs the planner chain:
rule table -> resource gate -> local LLM (cloud off). Record-only; never executes.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from mendro.config.loader import load_policy
from mendro.config.settings import LLMSettings, MatcherSettings
from mendro.evidence.base import EvidenceError
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.live_feed import LiveTrackerFeed, _scope_roots_for_operations
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.models.clock import Clock, SystemClock
from mendro.models.core import FixPlan, Policy, Sample
from mendro.models.enums import FaultType, Operation
from mendro.models.interfaces import EvidenceSource
from mendro.planners.chain import PlannerChain
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import (
    GatedLLMPlanner,
    HttpOllamaTransport,
    LocalLLMRecorder,
    OllamaTransport,
)
from mendro.planners.recording import PlanRecorderWriter, RecordedPlanEntry
from mendro.planners.resource_gate import ResourceGate, ResourceProbe
from mendro.planners.rule_table import RuleTablePlanner

ALLOWED_RECORD_ROOTS: tuple[Path, ...] = (
    Path("evaluation/v3"),
    Path("evaluation/recorded_plans"),
)
EVIDENCE_SOURCE = "linux_fresh_read"  # no collector memory/state; reads via LinuxEvidenceSource
# Need >=2 samples for growth/rate; 2 samples gives first usable rate after one interval.
DEFAULT_WARMUP_SAMPLES: int = 2
# 30s interval => ~60s total warmup, matching tracker warm-up / runbook guidance.
DEFAULT_WARMUP_INTERVAL_S: float = 30.0


class _LLMFlags(Protocol):
    def llm_running(self) -> bool: ...


class LivePlanResult(BaseModel):
    """Validated output for one live planning run (record-only)."""

    model_config = ConfigDict(frozen=True)

    fault_type: FaultType
    plan: FixPlan | None
    evidence_source: str = EVIDENCE_SOURCE
    evidence_summary: dict[str, Any]
    tracker_states: dict[str, Any]
    llm_running: bool
    timings_ms: dict[str, float]
    errors: list[str] = Field(default_factory=list)


class SystemResourceProbe:
    """Probe free RAM/disk using stdlib (no psutil)."""

    def free_ram_mb(self) -> float:
        page_size = int(os.sysconf("SC_PAGE_SIZE"))
        # Prefer SC_AVPHYS_PAGES (available) when present.
        avail_name = "SC_AVPHYS_PAGES"
        if hasattr(os, "sysconf_names") and avail_name in os.sysconf_names:
            pages = int(os.sysconf(avail_name))
        else:
            pages = int(os.sysconf("SC_PHYS_PAGES"))
        return (pages * page_size) / (1024 * 1024)

    def free_disk_mb(self) -> float:
        usage = shutil.disk_usage(Path("/"))
        return float(usage.free) / (1024 * 1024)


def _policy_scope_roots(policy: Policy) -> tuple[str, ...]:
    roots: list[str] = []
    for spec in policy.actions.values():
        for root in spec.scope_roots:
            if root.startswith("/"):
                roots.append(root)
    seen: set[str] = set()
    out: list[str] = []
    for root in roots:
        if root not in seen:
            seen.add(root)
            out.append(root)
    return tuple(out)


def _watched_targets(policy: Policy) -> tuple[tuple[str, ...], tuple[str, ...]]:
    folder_paths = _scope_roots_for_operations(
        policy, (Operation.CLEAR_TEMP, Operation.ROTATE_LOGS)
    )
    process_names = _scope_roots_for_operations(policy, (Operation.RESTART_APPLICATION,))
    return folder_paths, process_names


def _evidence_summary(
    evidence: EvidenceSource,
    folder_paths: tuple[str, ...],
    process_names: tuple[str, ...],
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    summary: dict[str, Any] = {
        "metrics": None,
        "paths": {},
        "processes": {},
        "notes": "fresh read via LinuxEvidenceSource; not collector memory",
    }
    try:
        metrics = evidence.metrics()
        summary["metrics"] = metrics.model_dump(mode="json")
    except Exception as exc:
        errors.append(f"metrics: {exc}")

    for path in folder_paths:
        try:
            info = evidence.path_info(path)
            # keep bounded, useful fields
            summary["paths"][path] = {
                "path": str(info.get("path", path)),
                "exists": bool(info.get("exists", False)),
                "is_dir": info.get("is_dir"),
                "size_bytes": info.get("size_bytes"),
                "is_symlink": info.get("is_symlink"),
            }
        except Exception as exc:
            errors.append(f"path_info:{path}: {exc}")
            summary["paths"][path] = {"error": str(exc)}

    for name in process_names:
        try:
            info = evidence.process_info(name)
            summary["processes"][name] = {
                "name": str(info.get("name", name)),
                "ram_pct": info.get("ram_pct"),
                "pid": info.get("pid"),
                "unit": info.get("unit"),
            }
        except Exception as exc:
            errors.append(f"process_info:{name}: {exc}")
            summary["processes"][name] = {"error": str(exc)}

    return summary, errors


def _tracker_states(
    folder_tracker: FolderGrowthTracker,
    process_tracker: ProcessMemoryTracker,
    folder_paths: tuple[str, ...],
    process_names: tuple[str, ...],
) -> dict[str, Any]:
    return {
        "folder_growth_bytes_per_min": {
            path: folder_tracker.growth_bytes_per_min(path) for path in folder_paths
        },
        "process_ram_rise_pct": {
            name: process_tracker.ram_rise_pct(name) for name in process_names
        },
    }


def _read_mem_pct() -> float:
    total = None
    available = None
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                total = float(line.split()[1])
            elif line.startswith("MemAvailable:"):
                available = float(line.split()[1])
    except Exception as exc:
        raise EvidenceError(f"cannot read /proc/meminfo: {exc}") from exc
    if total is None or available is None or total <= 0:
        raise EvidenceError("MemTotal/MemAvailable missing in /proc/meminfo")
    return max(0.0, min(100.0, ((total - available) / total) * 100.0))


def _read_disk_pct(path: str = "/") -> float:
    try:
        usage = shutil.disk_usage(path)
    except Exception as exc:
        raise EvidenceError(f"cannot read disk usage for {path}: {exc}") from exc
    total = usage.total
    if total <= 0:
        raise EvidenceError(f"invalid disk total for {path}")
    return max(0.0, min(100.0, ((total - usage.free) / total) * 100.0))


class LinuxMetricsProvider:
    """Fresh metrics provider for live planning (no collector memory).

    Provides current RAM/disk pct from /proc + filesystem stats. CPU/net/growth
    are reported as 0.0 because this command does not keep a sample history.
    """

    def __init__(self, *, clock: Clock, disk_path: str = "/") -> None:
        self._clock = clock
        self._disk_path = disk_path

    def __call__(self) -> Sample:
        return Sample(
            timestamp=self._clock.now(),
            cpu_pct=0.0,
            ram_pct=_read_mem_pct(),
            disk_pct=_read_disk_pct(self._disk_path),
            disk_growth_pct_per_min=0.0,
            net_kbps=0.0,
            during_incident=False,
            llm_running=False,
        )


def build_live_evidence(
    policy: Policy, *, clock: Clock | None = None, disk_path: str = "/"
) -> LinuxEvidenceSource:
    """Build LinuxEvidenceSource scoped to policy filesystem roots.

    Reads fresh evidence itself (no reliance on collector memory). Metrics are
    best-effort point-in-time Linux readings; growth/cpu/net are not derived here.
    """
    clk = clock or SystemClock()
    total_ram_bytes = int(os.sysconf("SC_PHYS_PAGES")) * int(os.sysconf("SC_PAGE_SIZE"))
    return LinuxEvidenceSource(
        metrics_provider=LinuxMetricsProvider(clock=clk, disk_path=disk_path),
        total_ram_bytes=total_ram_bytes,
        scope_roots=list(_policy_scope_roots(policy)),
    )


def build_live_planner_chain(
    *,
    policy: Policy,
    folder_tracker: FolderGrowthTracker,
    process_tracker: ProcessMemoryTracker,
    llm_flags: LLMFlagProvider,
    transport: OllamaTransport,
    resource_probe: ResourceProbe,
    settings: LLMSettings | None = None,
    matcher_settings: MatcherSettings | None = None,
) -> PlannerChain:
    """Build rule-table -> resource-gate -> local-LLM chain (cloud off)."""
    llm_settings = settings or LLMSettings()
    rule_planner = RuleTablePlanner(
        policy=policy,
        tracker=folder_tracker,
        mem_tracker=process_tracker,
        settings=matcher_settings or MatcherSettings(),
    )
    recorder = LocalLLMRecorder(
        settings=llm_settings,
        policy=policy,
        transport=transport,
        rag=None,
        flags=llm_flags,
        writer=None,
        output_path=None,
    )
    gated = GatedLLMPlanner(gate=ResourceGate(llm_settings, resource_probe), recorder=recorder)
    return PlannerChain([rule_planner, gated])


def run_live_plan(
    *,
    fault_type: FaultType,
    evidence: EvidenceSource,
    policy: Policy,
    llm_flags: LLMFlagProvider,
    folder_tracker: FolderGrowthTracker,
    process_tracker: ProcessMemoryTracker,
    clock: Clock | None = None,
    transport: OllamaTransport | None = None,
    resource_probe: ResourceProbe | None = None,
    settings: LLMSettings | None = None,
    warmup_samples: int = 1,
    warmup_interval_s: float = DEFAULT_WARMUP_INTERVAL_S,
    sleep_fn: Any = None,
) -> LivePlanResult:
    """Run one live planning pass. Reads fresh evidence; never executes.

    warmup_samples defaults to 1 for library callers; CLI defaults to
    DEFAULT_WARMUP_SAMPLES so growth can be computed live.
    """
    clock = clock or SystemClock()
    sleep = sleep_fn or time.sleep
    if warmup_samples < 1:
        raise ValueError("warmup_samples must be >= 1")
    if warmup_interval_s < 0:
        raise ValueError("warmup_interval_s must be >= 0")
    timings_ms: dict[str, float] = {}
    errors: list[str] = []

    folder_paths, process_names = _watched_targets(policy)
    feed = LiveTrackerFeed(
        evidence=evidence,
        folder_tracker=folder_tracker,
        process_tracker=process_tracker,
        clock=clock,
        policy=policy,
        llm_flags=llm_flags,
    )

    t0 = time.perf_counter()
    for i in range(warmup_samples):
        feed.sample_once()
        if i < warmup_samples - 1:
            sleep(warmup_interval_s)
    timings_ms["feed_ms"] = round((time.perf_counter() - t0) * 1000, 3)

    t1 = time.perf_counter()
    evidence_summary, evidence_errors = _evidence_summary(evidence, folder_paths, process_names)
    timings_ms["evidence_summary_ms"] = round((time.perf_counter() - t1) * 1000, 3)
    errors.extend(evidence_errors)

    planner = build_live_planner_chain(
        policy=policy,
        folder_tracker=folder_tracker,
        process_tracker=process_tracker,
        llm_flags=llm_flags,
        transport=transport or HttpOllamaTransport(settings or LLMSettings()),
        resource_probe=resource_probe or SystemResourceProbe(),
        settings=settings,
    )

    plan: FixPlan | None = None
    t2 = time.perf_counter()
    try:
        plan = planner.plan(fault_type, evidence)
    except Exception as exc:  # noqa: BLE001 - boundary: return structured error result
        errors.append(f"planner: {exc}")
    timings_ms["plan_ms"] = round((time.perf_counter() - t2) * 1000, 3)

    return LivePlanResult(
        fault_type=fault_type,
        plan=plan,
        evidence_source=EVIDENCE_SOURCE,
        evidence_summary=evidence_summary,
        tracker_states=_tracker_states(
            folder_tracker, process_tracker, folder_paths, process_names
        ),
        llm_running=llm_flags.llm_running(),
        timings_ms=timings_ms,
        errors=errors,
    )


def _validate_record_path(record: Path) -> Path:
    resolved = record.resolve()
    cwd = Path.cwd().resolve()
    allowed = [(cwd / root).resolve() for root in ALLOWED_RECORD_ROOTS]
    if not any(resolved.is_relative_to(root) for root in allowed):
        roots = ", ".join(str(r) for r in ALLOWED_RECORD_ROOTS)
        raise ValueError(f"--record must be under one of: {roots}")
    if resolved.suffix != ".jsonl":
        raise ValueError("--record must end with .jsonl")
    return resolved


def _write_record(result: LivePlanResult, record_path: Path) -> None:
    if result.plan is None:
        return
    writer = PlanRecorderWriter()
    entry = RecordedPlanEntry(
        plan=result.plan,
        origin="recorded",
        model_name="live-planner",
        model_digest=None,
        backend="local",
        prompt=None,
        prompt_ref=None,
        evidence={
            "fault_type": result.fault_type.value,
            "evidence_source": result.evidence_source,
            "tracker_states": result.tracker_states,
            "llm_running": result.llm_running,
        },
        timestamp=time.time(),
        platform="linux",
    )
    writer.write_record(entry, record_path)


def main(
    argv: list[str] | None = None,
    *,
    _run_live_plan: Any = None,
    _build_live_evidence: Any = None,
    _load_policy: Any = None,
    _clock: Clock | None = None,
    _llm_flags: LLMFlagProvider | None = None,
) -> int:
    """CLI: live planning (record-only). Never executes plans."""
    parser = argparse.ArgumentParser(description="Run Mendro V3 live planner (record-only)")
    parser.add_argument("--fault", required=True, choices=[f.value for f in FaultType])
    parser.add_argument("--record", type=Path, default=None)
    parser.add_argument("--policy", type=Path, default=None)
    parser.add_argument(
        "--warmup-samples",
        type=int,
        default=DEFAULT_WARMUP_SAMPLES,
        help="Number of fresh evidence samples before planning (>=2 needed for growth rate).",
    )
    parser.add_argument(
        "--warmup-interval-s",
        type=float,
        default=DEFAULT_WARMUP_INTERVAL_S,
        help="Seconds between warmup samples (default 30s => ~60s total warmup).",
    )
    args = parser.parse_args(argv)

    try:
        fault_type = FaultType(args.fault)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
        return 2

    record_path: Path | None = None
    if args.record is not None:
        try:
            record_path = _validate_record_path(args.record)
        except ValueError as exc:
            print(json.dumps({"error": str(exc)}), flush=True)
            return 2

    run_live_plan_fn = _run_live_plan or run_live_plan
    build_live_evidence_fn = _build_live_evidence or build_live_evidence
    load_policy_fn = _load_policy or load_policy
    clock = _clock or SystemClock()
    llm_flags = _llm_flags or LLMFlagProvider()

    try:
        policy = load_policy_fn(args.policy)
        evidence = build_live_evidence_fn(policy, clock=clock)
        folder_tracker = FolderGrowthTracker(clock=clock)
        process_tracker = ProcessMemoryTracker(clock=clock)

        # Read fresh evidence (no collector memory). Warmup samples feed trackers so
        # growth can be computed live; default 2 samples @ 30s gives a first rate.
        result = run_live_plan_fn(
            fault_type=fault_type,
            evidence=evidence,
            policy=policy,
            llm_flags=llm_flags,
            folder_tracker=folder_tracker,
            process_tracker=process_tracker,
            clock=clock,
            warmup_samples=args.warmup_samples,
            warmup_interval_s=args.warmup_interval_s,
        )

        if record_path is not None:
            _write_record(result, record_path)

        print(result.model_dump_json(indent=2), flush=True)
        if result.errors and result.plan is None:
            return 1
        return 0 if result.plan is not None else 3
    except KeyboardInterrupt:
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(json.dumps({"error": str(exc), "fault_type": args.fault}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
