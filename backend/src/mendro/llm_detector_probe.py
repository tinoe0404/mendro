"""Detector-on llm_running false-detection probe for V4 (Task C).

Collects >= min_train_samples clean samples at interval_s, trains the
Isolation Forest (confirming mode == 'model'), runs local LLM inference
with LLMFlagProvider active, collects post-LLM samples, and reports counts.
Never executes fix plans and never runs testbed faults.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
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
from mendro.detector.retrain import Retrainer
from mendro.detector.types import DetectionMode
from mendro.main import CompositeFlagProvider, thresholds_from_policy
from mendro.models.clock import SystemClock
from mendro.models.core import Policy, Sample
from mendro.models.enums import FaultType
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import HttpOllamaTransport, OllamaTransport, fix_plan_json_schema
from mendro.storage.sample_repository import SqliteSampleRepository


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
    parser.add_argument("--runs", default=3, type=int)
    parser.add_argument("--post-samples", default=10, type=int)
    parser.add_argument("--policy", default=str(DEFAULT_POLICY_PATH), type=str)
    return parser.parse_args(argv)


def _step_once(
    collector: Collector,
    detector: Detector,
    repo: SqliteSampleRepository,
) -> Sample:
    sample = collector.collect()
    detection = detector.observe(sample)
    repo.add(sample)
    repo.write_detection(sample.timestamp, detection.score, int(detection.level))
    return sample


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

    # 1. Collect >= min_train_samples clean samples at interval_s and train model.
    for _ in range(args.min_train_samples):
        sleeper(args.interval_s)
        _step_once(collector, detector, repo)

    bundle = retrainer.retrain()
    if bundle is not None:
        detector.swap_bundle(bundle)
    if detector.mode is not DetectionMode.MODEL:
        print(
            json.dumps(
                {
                    "error": "Detector did not enter mode=model",
                    "mode": detector.mode.value,
                }
            )
        )
        repo.close()
        return 1

    # 2. Run local LLM inference with llm_running=True while collecting samples.
    llm_settings = LLMSettings(model_tag=args.model_tag)
    effective_transport = (
        transport if transport is not None else HttpOllamaTransport(settings=llm_settings)
    )
    schema = fix_plan_json_schema()
    prompt = json.dumps({"fault_type": FaultType.UNKNOWN.value, "note": "healthy probe"})
    for run_idx in range(args.runs):
        with llm_flags.active():
            keep_alive = "0" if run_idx == args.runs - 1 else llm_settings.probe_keep_alive
            effective_transport.generate(
                prompt=prompt,
                json_schema=schema,
                model_tag=args.model_tag,
                max_tokens=llm_settings.max_tokens,
                keep_alive=keep_alive,
            )
            sleeper(args.interval_s)
            _step_once(collector, detector, repo)

    # 3. Collect post-LLM samples immediately after llm_running returns to False.
    for _ in range(args.post_samples):
        sleeper(args.interval_s)
        _step_once(collector, detector, repo)

    with sqlite3.connect(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM metric_sample").fetchone()[0]
        llm_rows = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(during_incident), 0), COALESCE(MAX(detection_level), 0)"
            " FROM metric_sample WHERE llm_running = 1"
        ).fetchone()
        post_rows = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(during_incident), 0), COALESCE(MAX(detection_level), 0)"
            " FROM (SELECT during_incident, detection_level FROM metric_sample"
            " WHERE llm_running = 0 ORDER BY ts DESC LIMIT ?)",
            (args.post_samples,),
        ).fetchone()

    repo.close()
    payload: dict[str, Any] = {
        "mode": detector.mode.value,
        "train_samples": args.min_train_samples,
        "total_samples": int(total),
        "llm_running_samples": int(llm_rows[0]),
        "during_incident_llm": int(llm_rows[1]),
        "max_detection_level_llm": int(llm_rows[2]),
        "post_llm_samples": int(post_rows[0]),
        "during_incident_post_llm": int(post_rows[1]),
        "max_detection_level_post_llm": int(post_rows[2]),
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
