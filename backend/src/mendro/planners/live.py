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
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.live_feed import LiveTrackerFeed, scope_roots_for_operations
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
# Disk growth needs >=3 points inside the sliding window for a real slope.
GROWTH_MIN_POINTS: int = 3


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
    plan_source: str | None = None
    model_name: str | None = None
    model_digest: str | None = None
    rag_enabled: bool = False


class LiveMetricsSampler:
    """Produces real Samples using a RawReader + collector rate calculators.

    Reuses PsutilReader (default) and the same rate calculators as the collector.
    No invented values: rates/growth come from observed deltas.
    """

    def __init__(
        self,
        *,
        reader: Any,
        clock: Clock,
        growth_window_s: float = 120.0,
        flags: Any = None,
    ) -> None:
        from mendro.collector.ports import NullFlags
        from mendro.collector.rates import DiskGrowthTracker, RateCalculator

        self._reader = reader
        self._clock = clock
        self._flags = flags or NullFlags()
        self._growth = DiskGrowthTracker(window_s=growth_window_s, min_points=GROWTH_MIN_POINTS)
        self._rates = RateCalculator()
        self._latest: Sample | None = None
        self._primed = False
        self._last_growth_pct_per_min: float | None = None

    def prime(self) -> None:
        """Prime reader and seed rate baselines (no Sample produced)."""
        from mendro.collector.rates import DiskGrowthTracker, RateCalculator

        self._growth = DiskGrowthTracker(
            window_s=self._growth._window_s, min_points=GROWTH_MIN_POINTS
        )
        self._rates = RateCalculator()
        self._latest = None
        self._primed = False
        self._last_growth_pct_per_min = None
        self._reader.prime()
        raw = self._reader.read()
        ts = self._clock.now()
        self._rates.update(ts, raw.net_bytes_total)
        self._growth.update(ts, raw.disk_pct)
        self._primed = True

    def sample(self) -> Sample:
        """Read fresh metrics and compute a real Sample."""
        if not self._primed:
            raise RuntimeError("prime() must be called first")
        raw = self._reader.read()
        ts = self._clock.now()
        net_kbps = self._rates.update(ts, raw.net_bytes_total)
        disk_growth = self._growth.update(ts, raw.disk_pct)
        # A real rate needs >=3 points still inside the sliding window; fewer
        # points (e.g. long intervals evicting the seed) mean unknown, not zero.
        self._last_growth_pct_per_min = (
            disk_growth if self._growth.point_count >= GROWTH_MIN_POINTS else None
        )
        sample = Sample(
            timestamp=ts,
            cpu_pct=raw.cpu_pct,
            ram_pct=raw.ram_pct,
            disk_pct=raw.disk_pct,
            disk_growth_pct_per_min=disk_growth,
            net_kbps=net_kbps,
            during_incident=self._flags.during_incident(),
            llm_running=self._flags.llm_running(),
        )
        self._latest = sample
        return sample

    def growth_pct_per_min(self) -> float | None:
        """Return disk growth rate, or None when not enough samples exist."""
        return self._last_growth_pct_per_min

    def latest(self) -> Sample:
        if self._latest is None:
            raise RuntimeError("no sample available")
        return self._latest

    def __call__(self) -> Sample:
        return self.latest()


class SystemResourceProbe:
    """Probe free RAM/disk using stdlib (no psutil)."""

    def __init__(
        self,
        *,
        meminfo_path: Path = Path("/proc/meminfo"),
        disk_path: str | Path = "/",
    ) -> None:
        self._meminfo_path = Path(meminfo_path)
        self._disk_path = Path(disk_path)

    def free_ram_mb(self) -> float:
        # Prefer MemAvailable (Linux) for a realistic "available" figure.
        try:
            for line in self._meminfo_path.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemAvailable:"):
                    kb = float(line.split()[1])
                    return kb / 1024.0
        except Exception:
            pass
        # Fallback: sysconf available pages.
        page_size = int(os.sysconf("SC_PAGE_SIZE"))
        avail_name = "SC_AVPHYS_PAGES"
        if hasattr(os, "sysconf_names") and avail_name in os.sysconf_names:
            pages = int(os.sysconf(avail_name))
        else:
            pages = int(os.sysconf("SC_PHYS_PAGES"))
        return (pages * page_size) / (1024 * 1024)

    def free_disk_mb(self) -> float:
        usage = shutil.disk_usage(self._disk_path)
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
    folder_paths = scope_roots_for_operations(policy, (Operation.CLEAR_TEMP, Operation.ROTATE_LOGS))
    process_names = scope_roots_for_operations(policy, (Operation.RESTART_APPLICATION,))
    return folder_paths, process_names


def _evidence_summary(
    evidence: EvidenceSource,
    folder_paths: tuple[str, ...],
    process_names: tuple[str, ...],
    *,
    metrics_sampler: LiveMetricsSampler | None = None,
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
        if metrics_sampler is not None:
            # No real 3-point slope inside the window => null, never fabricated 0.0.
            summary["metrics"]["disk_growth_pct_per_min"] = metrics_sampler.growth_pct_per_min()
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
                "main_pid": info.get("main_pid"),
                "control_group": info.get("control_group"),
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


def build_live_metrics_sampler(
    *,
    clock: Clock,
    disk_path: str = "/",
    growth_window_s: float = 120.0,
) -> LiveMetricsSampler:
    """Build a real metrics sampler using PsutilReader + collector rate calculators."""
    from mendro.collector.own_processes import OwnProcessSet
    from mendro.collector.reader import PsutilReader

    reader = PsutilReader(disk_path=disk_path, own=OwnProcessSet())
    return LiveMetricsSampler(reader=reader, clock=clock, growth_window_s=growth_window_s)


def build_live_evidence(
    policy: Policy,
    *,
    clock: Clock | None = None,
    disk_path: str = "/",
    metrics_provider: Any = None,
) -> LinuxEvidenceSource:
    """Build LinuxEvidenceSource scoped to policy filesystem roots.

    Reads fresh evidence itself (no reliance on collector memory). When no
    metrics_provider is supplied, uses PsutilReader + collector rate calculators
    (no invented values).
    """
    clk = clock or SystemClock()
    provider = metrics_provider or build_live_metrics_sampler(clock=clk, disk_path=disk_path)
    total_ram_bytes = int(os.sysconf("SC_PHYS_PAGES")) * int(os.sysconf("SC_PAGE_SIZE"))
    return LinuxEvidenceSource(
        metrics_provider=provider,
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
    metrics_sampler: LiveMetricsSampler | None = None,
) -> LivePlanResult:
    """Run one live planning pass. Reads fresh evidence; never executes.

    warmup_samples defaults to 1 for library callers; CLI defaults to
    DEFAULT_WARMUP_SAMPLES so growth can be computed live.
    """
    clock = clock or SystemClock()
    sleep = sleep_fn or time.sleep
    if warmup_samples < 1:
        raise ValueError("warmup_samples must be >= 1")
    if warmup_interval_s <= 0:
        raise ValueError("warmup_interval_s must be > 0")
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
    if metrics_sampler is not None:
        metrics_sampler.prime()
    for i in range(warmup_samples):
        if i > 0:
            sleep(warmup_interval_s)
        elif metrics_sampler is not None:
            # ensure a real time delta after prime() seed
            sleep(warmup_interval_s)
        if metrics_sampler is not None:
            metrics_sampler.sample()
        feed.sample_once()
    timings_ms["feed_ms"] = round((time.perf_counter() - t0) * 1000, 3)

    t1 = time.perf_counter()
    evidence_summary, evidence_errors = _evidence_summary(
        evidence, folder_paths, process_names, metrics_sampler=metrics_sampler
    )
    timings_ms["evidence_summary_ms"] = round((time.perf_counter() - t1) * 1000, 3)
    errors.extend(evidence_errors)

    class _CapturingTransport:
        def __init__(self, inner: OllamaTransport) -> None:
            self.inner = inner
            self.last_model_name: str | None = None
            self.last_model_digest: str | None = None

        def generate(self, **kwargs: Any) -> Any:
            result = self.inner.generate(**kwargs)
            self.last_model_name = getattr(result, "model_name", None)
            self.last_model_digest = getattr(result, "model_digest", None)
            return result

    base_transport = transport or HttpOllamaTransport(settings or LLMSettings())
    capturing = _CapturingTransport(base_transport)

    planner = build_live_planner_chain(
        policy=policy,
        folder_tracker=folder_tracker,
        process_tracker=process_tracker,
        llm_flags=llm_flags,
        transport=capturing,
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

    plan_source = plan.source.value if plan is not None else None
    model_name = capturing.last_model_name if plan_source == "llm" else None
    model_digest = capturing.last_model_digest if plan_source == "llm" else None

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
        plan_source=plan_source,
        model_name=model_name,
        model_digest=model_digest,
        rag_enabled=False,
    )


def _validate_record_path(record: Path, *, plan_source: str | None = None) -> Path:
    resolved = record.resolve()
    cwd = Path.cwd().resolve()
    allowed_roots = ALLOWED_RECORD_ROOTS
    if plan_source == "llm":
        allowed_roots = (Path("evaluation/recorded_plans"),)
    elif plan_source == "rule":
        allowed_roots = (Path("evaluation/v3"),)
    allowed = [(cwd / root).resolve() for root in allowed_roots]
    if not any(resolved.is_relative_to(root) for root in allowed):
        roots = ", ".join(str(r) for r in allowed_roots)
        raise ValueError(f"--record must be under one of: {roots}")
    if resolved.suffix != ".jsonl":
        raise ValueError("--record must end with .jsonl")
    return resolved


def _write_record(result: LivePlanResult, record_path: Path) -> None:
    if result.plan is None:
        return
    source = result.plan_source or result.plan.source.value
    _validate_record_path(record_path, plan_source=source)
    writer = PlanRecorderWriter()
    entry = RecordedPlanEntry(
        plan=result.plan,
        origin="recorded",
        model_name=result.model_name or source,
        model_digest=result.model_digest,
        backend="local",
        prompt=None,
        prompt_ref=None,
        evidence={
            "fault_type": result.fault_type.value,
            "evidence_source": result.evidence_source,
            "tracker_states": result.tracker_states,
            "llm_running": result.llm_running,
            "plan_source": source,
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
        "--disk-path",
        default="/",
        help="Filesystem whose usage feeds the metrics sampler (resource gate stays on /).",
    )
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
    parser.add_argument(
        "--model-tag",
        default=None,
        help="Override LLMSettings.model_tag (defaults to LLMSettings().model_tag).",
    )
    args = parser.parse_args(argv)

    try:
        fault_type = FaultType(args.fault)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
        return 2

    try:
        if args.warmup_samples < 2:
            raise ValueError("--warmup-samples must be >= 2")
        if args.warmup_interval_s <= 0:
            raise ValueError("--warmup-interval-s must be > 0")
        llm_settings = (
            LLMSettings(model_tag=args.model_tag.strip())
            if args.model_tag is not None
            else LLMSettings()
        )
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
        metrics_sampler = build_live_metrics_sampler(clock=clock, disk_path=args.disk_path)
        evidence = build_live_evidence_fn(policy, clock=clock, metrics_provider=metrics_sampler)
        folder_tracker = FolderGrowthTracker(clock=clock)
        process_tracker = ProcessMemoryTracker(clock=clock)

        # Read fresh evidence (no collector memory). Warmup samples feed trackers and
        # metrics sampler so growth/rates are computed live (no invented values).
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
            metrics_sampler=metrics_sampler,
            settings=llm_settings,
        )

        if record_path is not None:
            try:
                _write_record(result, record_path)
            except ValueError as exc:
                print(json.dumps({"error": str(exc), "fault_type": args.fault}), flush=True)
                return 2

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
