"""H4 LLM latency probe (record-only).

Runs in-process with a collector service (shared LLMFlagProvider) so llm_running
appears in stored samples. Never executes plans, never touches verifier.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from pathlib import Path
from statistics import median
from typing import Any

import httpx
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

# 1s gives the collector several chances to store llm_running samples during a
# short inference window; the default 5s interval can miss it entirely.
PROBE_COLLECTOR_INTERVAL_S: float = 1.0


MEASURED_FAULT_TYPE = FaultType.DISK_TEMP_FILES


class LatencyRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str  # "cold" | "warm"
    fault_type: str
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


def _is_timeout(exc: BaseException) -> bool:
    return isinstance(exc, (TimeoutError, httpx.TimeoutException))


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
                fault_type=MEASURED_FAULT_TYPE.value,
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
            MEASURED_FAULT_TYPE,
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
                keep_alive=settings.probe_keep_alive,
            )
        inference_ms = (time.perf_counter() - t2) * 1000
        model_digest = result.model_digest

        t3 = time.perf_counter()
        validate_untrusted_plan(result.raw_text, fault_type=MEASURED_FAULT_TYPE, policy=policy)
        validate_ms = (time.perf_counter() - t3) * 1000
        accepted = True
    except Exception as exc:  # noqa: BLE001 - probe must record failures
        timed_out = _is_timeout(exc)
        rejected_reason = f"timeout:{exc}" if timed_out else f"error:{exc}"
    finally:
        total_ms = (time.perf_counter() - t_total) * 1000

    return LatencyRun(
        kind=kind,
        fault_type=MEASURED_FAULT_TYPE.value,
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
    inconclusive = len(timeouts) > 0
    note = (
        "Pre-committed rule: 7B if median warm total under 30 s with no gate refusals "
        "or timeouts. This line applies the rule; it does not choose for the developer."
    )
    if inconclusive:
        note += " Result is inconclusive because at least one timeout occurred."
    model_latency_rule = {
        "model_tag": model_tag,
        "median_warm_total_ms": warm_median,
        "median_warm_under_30s": under_30s,
        "no_gate_refusals": no_gate_refusals,
        "no_timeouts": no_timeouts,
        "inconclusive": inconclusive,
        "passes_rule": bool(under_30s and no_gate_refusals and no_timeouts),
        "note": note,
    }
    return {
        "median_warm_total_ms": warm_median,
        "gate_refusals": len(gate_refusals),
        "timeouts": len(timeouts),
        "timeout_count": len(timeouts),
        "read_timeout_s": None,
        "fault_type_measured": MEASURED_FAULT_TYPE.value,
        "prompt_mode": "minimal_no_rag",
        "prompt_note": (
            "Probe uses a fixed minimal prompt with no RAG entries. "
            "Real planner prompts may be larger/slower when RAG entries are included; "
            "apply the latency rule as a signal, not a full-production upper bound."
        ),
        "cold_run_definition": "first_run_only",
        "local_llm_recorder_exercised": False,
        "notes": [
            "cold = first run only",
            "LocalLLMRecorder is not exercised by this probe",
            (
                "duration depends on model load and inference; "
                "cold run can be much slower than warm runs"
            ),
        ],
        "model_latency_rule": model_latency_rule,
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
    during_run: Any = None,
) -> LatencyProbeResult:
    if runs < 1:
        raise ValueError("runs must be >= 1")
    cfg = settings or LLMSettings()
    all_runs: list[LatencyRun] = []
    # Unload model before cold run so the cold measurement is actually cold.
    unload = getattr(transport, "unload", None)
    unload_result: dict[str, Any] = {"attempted": False, "ok": None, "error": None}
    if callable(unload):
        unload_result["attempted"] = True
        try:
            ok = unload(model_tag)
            unload_result["ok"] = bool(ok) if ok is not None else None
        except Exception as exc:  # noqa: BLE001 - probe must record unload failures
            unload_result["ok"] = False
            unload_result["error"] = str(exc)
    # one cold run reported separately, then N warm runs
    for i in range(runs + 1):
        kind = "cold" if i == 0 else "warm"
        if during_run is not None:
            during_run()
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
    # Unload model at probe end to leave the VM in a clean state.
    unload_end: dict[str, Any] = {"attempted": False, "ok": None, "error": None}
    if callable(unload):
        unload_end["attempted"] = True
        try:
            ok = unload(model_tag)
            unload_end["ok"] = bool(ok) if ok is not None else None
        except Exception as exc:  # noqa: BLE001 - probe must record unload failures
            unload_end["ok"] = False
            unload_end["error"] = str(exc)
    summary = _summary(all_runs, model_tag)
    summary["read_timeout_s"] = cfg.read_timeout_s
    summary["unload"] = unload_result
    summary["unload_end"] = unload_end
    return LatencyProbeResult(model_tag=model_tag, runs=all_runs, summary=summary)


def _validate_output_path(path: Path) -> Path:
    resolved = path.resolve()
    cwd = Path.cwd().resolve()
    allowed = (cwd / ALLOWED_OUTPUT_ROOT).resolve()
    if not resolved.is_relative_to(allowed):
        raise ValueError(f"--output must be under {ALLOWED_OUTPUT_ROOT}")
    if resolved.suffix != ".jsonl":
        raise ValueError("--output must end with .jsonl")
    return resolved


def _count_llm_running_samples(db_path: Path) -> int:
    """Read-only count of stored llm_running samples."""
    import sqlite3

    con = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT COUNT(*) FROM metric_sample WHERE llm_running = 1").fetchone()
        return int(row[0]) if row else 0
    finally:
        con.close()


def _no_fault_posthoc_reevaluation(*, db_path: Path, policy: Policy) -> dict[str, Any]:
    """Post-hoc detector re-evaluation of stored llm_running samples.

    Not the live detector path and not proof of live behavior. Uses a fresh
    Detector with policy limits only (no trained scorer).
    """
    import sqlite3

    from mendro.config.settings import DetectorSettings
    from mendro.detector.detector import Detector
    from mendro.detector.limits import FixedLimits
    from mendro.detector.tracker import IncidentTracker
    from mendro.storage.sample_repository import SqliteSampleRepository

    thresholds = policy.thresholds
    limits = FixedLimits(
        cpu_pct=float(thresholds.get("cpu_pct", 90.0)),
        ram_pct=float(thresholds.get("ram_pct", 90.0)),
        disk_pct=float(thresholds.get("disk_pct", 90.0)),
        disk_growth_pct_per_min=float(thresholds.get("disk_growth_pct_per_min", 2.0)),
    )
    detector = Detector(limits=limits, tracker=IncidentTracker.from_settings(DetectorSettings()))

    with SqliteSampleRepository(db_path=db_path, read_only=True) as repo:
        samples = [s for s in repo.latest(10_000) if s.llm_running]
    samples.sort(key=lambda s: s.timestamp)

    # Read-only query for stored fields (real detector path fields stored in DB).
    stored_samples: list[dict[str, Any]] = []
    con = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    try:
        rows = con.execute(
            """
            SELECT ts, during_incident, detection_level
            FROM metric_sample
            WHERE llm_running = 1
            ORDER BY ts ASC
            """
        ).fetchall()
        for ts, during_incident, detection_level in rows:
            stored_samples.append(
                {
                    "timestamp": float(ts),
                    "stored_during_incident": bool(during_incident),
                    "stored_detection_level": detection_level,
                }
            )
    finally:
        con.close()

    levels: dict[str, int] = {}
    details: list[dict[str, Any]] = []
    for sample in samples:
        det = detector.observe(sample)
        name = det.level.name
        levels[name] = levels.get(name, 0) + 1
        details.append(
            {
                "timestamp": sample.timestamp,
                "level": name,
                "source": det.source.name,
                "score": det.score,
            }
        )
    inconclusive = len(stored_samples) == 0
    note = (
        "Flag visibility only; detection not tested. "
        "stored_samples are read-only fields from metric_sample (stored during_incident/"
        "detection_level). posthoc_reevaluated_samples are post-hoc re-evaluation only "
        "(not live detector path, not proof). Fresh Detector with policy limits/no scorer; "
        "D13 bypass applies. Post-hoc detection covers only the latest 10,000 rows."
    )
    if inconclusive:
        note += " Inconclusive: no llm_running samples were stored."
    return {
        "is_live_detector_path": False,
        "llm_running_samples": len(samples),
        "stored_samples": stored_samples,
        "levels": levels,
        "posthoc_reevaluated_samples": details,
        "inconclusive": inconclusive,
        "note": note,
    }


def main(argv: list[str] | None = None, **kwargs: Any) -> int:
    """H4 latency probe CLI.

    Runs in the same process as a CollectorService (shared LLMFlagProvider) writing
    to --db-path so llm_running appears in stored samples.
    """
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
        if args.runs < 1:
            raise ValueError("runs must be >= 1")
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
        return 2

    if str(args.db_path) == "/var/lib/mendro/mendro.db":
        print(json.dumps({"error": "--db-path must not be the production DB path"}), flush=True)
        return 2

    policy = kwargs.get("_policy") or load_policy(args.policy)
    llm_flags = kwargs.get("_llm_flags") or LLMFlagProvider()
    transport = kwargs.get("_transport") or HttpOllamaTransport(LLMSettings())
    resource_probe = kwargs.get("_resource_probe") or _resource_probe_default()
    clock = kwargs.get("_clock")
    during_run = kwargs.get("_during_run")
    collector_service = kwargs.get("_collector_service")
    started_here = False

    try:
        if collector_service is None:
            from contextlib import ExitStack

            from mendro.collector.collector import Collector
            from mendro.collector.own_processes import OwnProcessSet
            from mendro.collector.reader import PsutilReader
            from mendro.collector.service import CollectorService
            from mendro.config.settings import CollectorSettings
            from mendro.models.clock import SystemClock
            from mendro.storage.sample_repository import SqliteSampleRepository

            clock = clock or SystemClock()
            settings = CollectorSettings(
                db_path=str(args.db_path),
                otel_enabled=False,
                interval_s=PROBE_COLLECTOR_INTERVAL_S,
            )
            stack = ExitStack()
            repo = stack.enter_context(SqliteSampleRepository(db_path=args.db_path))
            reader = PsutilReader(disk_path=settings.disk_path, own=OwnProcessSet())
            collector = Collector.from_settings(settings, reader, clock, llm_flags)
            collector_service = CollectorService(
                collector=collector,
                store=repo,
                clock=clock,
                settings=settings,
                pruner=repo,
            )
            kwargs["_stack"] = stack
        else:
            # injected collector: ensure it shares the same flag object
            pass

        if not getattr(collector_service, "_started", False):
            collector_service.start()
            started_here = True

        probe_result = run_latency_probe(
            model_tag=args.model_tag,
            runs=args.runs,
            policy=policy,
            llm_flags=llm_flags,
            transport=transport,
            resource_probe=resource_probe,
            during_run=during_run,
        )

        if started_here:
            collector_service.stop()

        llm_running_samples_stored = _count_llm_running_samples(Path(args.db_path))

        no_fault_detection_levels = None
        if args.no_fault:
            no_fault_detection_levels = _no_fault_posthoc_reevaluation(
                db_path=Path(args.db_path), policy=policy
            )

        summary = dict(probe_result.summary)
        summary["llm_running_samples_stored"] = llm_running_samples_stored
        summary["probe_collector_interval_s"] = PROBE_COLLECTOR_INTERVAL_S
        if no_fault_detection_levels is not None:
            summary["no_fault_posthoc_reevaluation"] = no_fault_detection_levels
        probe_result = LatencyProbeResult(
            model_tag=probe_result.model_tag, runs=probe_result.runs, summary=summary
        )

        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8") as fh:
            for run in probe_result.runs:
                fh.write(run.model_dump_json() + "\n")
            fh.write(json.dumps({"summary": probe_result.summary}, sort_keys=True) + "\n")
        print(
            f"timeout_count={probe_result.summary.get('timeout_count')} "
            f"read_timeout_s={probe_result.summary.get('read_timeout_s')}",
            file=sys.stderr,
        )
        print(probe_result.model_dump_json(indent=2), flush=True)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}), flush=True)
        return 1
    finally:
        cleanup_stack: Any = kwargs.get("_stack")
        if cleanup_stack is not None:
            close = getattr(cleanup_stack, "close", None)
            if callable(close):
                close()
        if collector_service is not None and started_here:
            with contextlib.suppress(Exception):
                collector_service.stop()


def _resource_probe_default() -> ResourceProbe:
    from mendro.planners.live import SystemResourceProbe

    return SystemResourceProbe()


if __name__ == "__main__":
    raise SystemExit(main())
