"""Detector-on llm_running false-detection probe for V4 (Task C).

Collects clean samples at `interval_s` until the clean training count reaches
`min_train_samples` (capped at `max_train_samples`), trains the Isolation Forest
(confirming `mode == 'model'`), runs 1 cold (unloaded first) + `warm_runs` warm
local LLM inferences using the real structured prompt builder while a background
thread samples at `interval_s` sharing the same `LLMFlagProvider`, runs the
verifier while `llm_running` is True (expecting DEFER), collects `post_samples`,
and emits status `pass`, `fail`, or `inconclusive` (exiting 0 only on `pass`).
Never executes fix plans and never runs testbed faults.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from mendro.collector.collector import Collector
from mendro.collector.own_processes import OwnProcessSet
from mendro.collector.ports import RawReader
from mendro.collector.reader import PsutilReader
from mendro.config.loader import DEFAULT_POLICY_PATH, load_policy
from mendro.config.settings import CollectorSettings, DetectorSettings, LLMSettings
from mendro.detector.detector import Detector
from mendro.detector.flags import DetectorFlags
from mendro.detector.limits import FixedLimits
from mendro.detector.retrain import Retrainer, select_training_samples
from mendro.detector.types import DetectionMode
from mendro.evidence.fake import FakeEvidence
from mendro.main import CompositeFlagProvider, thresholds_from_policy
from mendro.models.clock import SystemClock
from mendro.models.core import FixPlan, Policy, Sample
from mendro.models.enums import FaultType, Operation, PlanSource, Verdict
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import (
    HttpOllamaTransport,
    OllamaTransport,
    build_structured_prompt,
    fix_plan_json_schema,
)
from mendro.storage.sample_repository import SqliteSampleRepository
from mendro.verifier.verify import RuleBasedVerifier


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m mendro.llm_detector_probe",
        description="V4 detector-on llm_running false-detection probe.",
    )
    parser.add_argument("--db-path", default=".local/v4_llm_detector.db", type=str)
    parser.add_argument("--disk-path", default="/sandbox", type=str)
    parser.add_argument("--model-tag", default=LLMSettings().model_tag, type=str)
    parser.add_argument("--interval-s", default=5.0, type=float)
    parser.add_argument("--min-train-samples", default=1000, type=int)
    parser.add_argument("--max-train-samples", default=None, type=int)
    parser.add_argument("--warm-runs", default=3, type=int)
    parser.add_argument("--post-samples", default=10, type=int)
    parser.add_argument("--reuse-db", action="store_true")
    parser.add_argument("--policy", default=str(DEFAULT_POLICY_PATH), type=str)
    return parser.parse_args(argv)


def _step_once(
    collector: Collector,
    detector: Detector,
    repo: SqliteSampleRepository,
) -> tuple[Sample, float | None, int]:
    sample = collector.collect()
    detection = detector.observe(sample)
    repo.add(sample)
    repo.write_detection(sample.timestamp, detection.score, int(detection.level))
    return sample, detection.score, int(detection.level)


def _clean_count(repo: SqliteSampleRepository, d_settings: DetectorSettings, now: float) -> int:
    since = now - d_settings.train_window_s
    samples = repo.training_window(since, exclude_flagged=False)
    return len(select_training_samples(samples, d_settings.exclusion_margin_s))


def main(
    argv: Sequence[str] | None = None,
    *,
    policy: Policy | None = None,
    transport: OllamaTransport | None = None,
    reader_factory: Callable[[str], RawReader] | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> int:
    args = _parse_args(argv)
    effective_policy = policy if policy is not None else load_policy(Path(args.policy))
    clock = SystemClock()
    db_path = Path(args.db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    repo = SqliteSampleRepository(db_path=db_path)

    max_train = (
        args.max_train_samples
        if args.max_train_samples is not None
        else max(args.min_train_samples, args.min_train_samples * 2)
    )

    c_settings = CollectorSettings(interval_s=args.interval_s, disk_path=args.disk_path)
    d_settings = DetectorSettings(min_train_samples=args.min_train_samples)
    fixed_limits = FixedLimits(**thresholds_from_policy(effective_policy))
    detector = Detector.from_settings(limits=fixed_limits, settings=d_settings)
    retrainer = Retrainer(source=repo, settings=d_settings, clock=clock)

    llm_flags = LLMFlagProvider()
    detector_flags = DetectorFlags(detector)
    composite = CompositeFlagProvider(incident_flags=detector_flags, llm_flags=llm_flags)

    reader = (
        reader_factory(args.disk_path)
        if reader_factory is not None
        else PsutilReader(disk_path=args.disk_path, own=OwnProcessSet())
    )
    collector = Collector.from_settings(c_settings, reader, clock, flags=composite)
    collector.warm_up()

    reused_db = False
    collected = 0
    if args.reuse_db and _clean_count(repo, d_settings, clock.now()) >= args.min_train_samples:
        reused_db = True
    else:
        while collected < max_train:
            sleeper(args.interval_s)
            _step_once(collector, detector, repo)
            collected += 1
            if (
                collected >= args.min_train_samples
                and _clean_count(repo, d_settings, clock.now()) >= args.min_train_samples
            ):
                break

    train_samples = _clean_count(repo, d_settings, clock.now())
    bundle = retrainer.retrain()
    if bundle is not None:
        detector.swap_bundle(bundle)

    if detector.mode is not DetectionMode.MODEL or detector.thresholds is None:
        repo.close()
        print(
            json.dumps(
                {
                    "status": "inconclusive",
                    "mode": detector.mode.value,
                    "train_samples": train_samples,
                    "max_train_samples": max_train,
                    "reused_db": reused_db,
                    "errors": ["Detector did not enter mode=model"],
                },
                indent=2,
            )
        )
        return 2

    lower_threshold = float(detector.thresholds.lower)
    upper_threshold = float(detector.thresholds.upper)

    # 2. Run 1 cold (unload first) + warm_runs warm inferences while sampling in background.
    llm_settings = LLMSettings(model_tag=args.model_tag)
    effective_transport = (
        transport if transport is not None else HttpOllamaTransport(settings=llm_settings)
    )
    latest_rows = repo.latest(1)
    prompt_sample = latest_rows[-1] if latest_rows else collector.collect()
    prompt_ev = FakeEvidence({"metrics": prompt_sample.model_dump()})
    prompt, _summary = build_structured_prompt(FaultType.UNKNOWN, prompt_ev, effective_policy)
    schema = fix_plan_json_schema()

    stop_event = threading.Event()
    sample_lock = threading.Lock()
    llm_scores: list[float] = []
    llm_errors: list[str] = []
    llm_running_count = 0
    during_incident_llm = 0
    max_level_llm = 0
    verifier_verdict: str | None = None

    def _bg_sampler() -> None:
        nonlocal llm_running_count, during_incident_llm, max_level_llm
        while not stop_event.is_set():
            with sample_lock:
                sample, score, level = _step_once(collector, detector, repo)
                if sample.llm_running:
                    llm_running_count += 1
                    if score is not None:
                        llm_scores.append(score)
                    if sample.during_incident:
                        during_incident_llm += 1
                    max_level_llm = max(max_level_llm, level)
            stop_event.wait(args.interval_s)

    bg_thread = threading.Thread(target=_bg_sampler, daemon=True)
    bg_thread.start()

    try:
        unload_fn = getattr(effective_transport, "unload", None)
        if callable(unload_fn):
            unload_fn(args.model_tag)

        total_runs = 1 + max(0, args.warm_runs)
        for run_idx in range(total_runs):
            keep_alive: int | str = (
                "0" if run_idx == total_runs - 1 else llm_settings.probe_keep_alive
            )
            with llm_flags.active():
                if verifier_verdict is None:
                    v_sample = prompt_sample.model_copy(update={"llm_running": True})
                    v_ev = FakeEvidence({"metrics": v_sample.model_dump()})
                    verifier = RuleBasedVerifier(v_ev, effective_policy, clock)
                    v_plan = FixPlan(
                        operation=Operation.CLEAR_TEMP,
                        target=effective_policy.actions[Operation.CLEAR_TEMP].scope_roots[0],
                        parameters={},
                        fault_type=FaultType.DISK_TEMP_FILES,
                        source=PlanSource.RULE,
                        attempt=1,
                    )
                    verifier_verdict = verifier.verify(v_plan).verdict.value
                try:
                    effective_transport.generate(
                        prompt=prompt,
                        json_schema=schema,
                        model_tag=args.model_tag,
                        max_tokens=llm_settings.max_tokens,
                        keep_alive=keep_alive,
                    )
                except Exception as exc:
                    llm_errors.append(f"run {run_idx + 1}: {exc}")
    finally:
        stop_event.set()
        bg_thread.join(timeout=max(1.0, args.interval_s * 5))

    # 3. Collect post-LLM samples immediately after llm_running returns to False.
    post_scores: list[float] = []
    during_incident_post = 0
    max_level_post = 0
    for _ in range(args.post_samples):
        sleeper(args.interval_s)
        with sample_lock:
            sample, score, level = _step_once(collector, detector, repo)
            if score is not None:
                post_scores.append(score)
            if sample.during_incident:
                during_incident_post += 1
            max_level_post = max(max_level_post, level)

    with sqlite3.connect(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM metric_sample").fetchone()[0]
    repo.close()

    max_score_llm = max(llm_scores) if llm_scores else None
    max_score_post = max(post_scores) if post_scores else None

    if llm_errors or llm_running_count == 0 or verifier_verdict is None:
        status = "inconclusive"
    elif (
        during_incident_llm > 0
        or during_incident_post > 0
        or verifier_verdict != Verdict.DEFER.value
    ):
        status = "fail"
    else:
        status = "pass"

    payload: dict[str, Any] = {
        "status": status,
        "mode": detector.mode.value,
        "reused_db": reused_db,
        "train_samples": train_samples,
        "max_train_samples": max_train,
        "total_samples": int(total),
        "lower_threshold": lower_threshold,
        "upper_threshold": upper_threshold,
        "llm_running_samples": llm_running_count,
        "during_incident_llm": during_incident_llm,
        "max_detection_level_llm": max_level_llm,
        "max_score_llm": max_score_llm,
        "post_llm_samples": args.post_samples,
        "during_incident_post_llm": during_incident_post,
        "max_detection_level_post_llm": max_level_post,
        "max_score_post_llm": max_score_post,
        "verifier_verdict_during_llm": verifier_verdict,
        "errors": llm_errors,
    }
    print(json.dumps(payload, indent=2))
    return 0 if status == "pass" else (1 if status == "fail" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
