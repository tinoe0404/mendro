"""Offline post-hoc frozen-model diagnostic for the V2 live run.

POST-HOC DIAGNOSTIC, not the live result.
Trains one frozen IsolationForest model on learning-period samples only,
without hourly retraining, and scores the pre-episode soak and all episodes
through the existing detector replay functions.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from mendro.collector.labels import load_fault_label
from mendro.config.loader import load_policy
from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.model import fit_bundle, score_samples, score_to_level
from mendro.detector.replay import (
    EpisodeInput,
    EpisodeResult,
    ReplaySample,
    SoakResult,
    replay_stream,
    score_episode,
    score_soak,
)
from mendro.detector.retrain import select_training_samples
from mendro.storage.sample_repository import SqliteSampleRepository

FAULT_ORDER: tuple[str, ...] = (
    "disk_temp_files",
    "disk_logs",
    "memory_leak",
    "service_down",
    "config_error",
)


@dataclass(frozen=True)
class FaultCounts:
    """Valid and detected episode counts for one fault type."""

    total: int
    valid: int
    detected: int
    detected_any: int


@dataclass(frozen=True)
class DiagnosticReport:
    """Side-by-side live vs frozen-model post-hoc diagnostic results."""

    learning_total_samples: int
    learning_clean_samples: int
    frozen_lower: float
    frozen_upper: float
    live_soak: SoakResult
    frozen_soak: SoakResult
    live_summary: dict[str, FaultCounts]
    frozen_summary: dict[str, FaultCounts]
    live_episodes: list[EpisodeResult]
    frozen_episodes: list[EpisodeResult]


def _summarize_episodes(episodes: list[EpisodeResult]) -> dict[str, FaultCounts]:
    """Group episode results by fault_type into FaultCounts."""
    grouped: dict[str, list[EpisodeResult]] = {ft: [] for ft in FAULT_ORDER}
    for ep in episodes:
        grouped.setdefault(ep.fault_type, []).append(ep)

    summary: dict[str, FaultCounts] = {}
    for ft, eps in grouped.items():
        summary[ft] = FaultCounts(
            total=len(eps),
            valid=sum(1 for e in eps if e.valid),
            detected=sum(1 for e in eps if e.valid and e.detected),
            detected_any=sum(1 for e in eps if e.detected),
        )
    return summary


def run_posthoc_diagnostic(
    db_path: Path,
    labels_dir: Path,
    policy_path: Path,
    soak_start_ts: float,
    settings: DetectorSettings | None = None,
) -> DiagnosticReport:
    """Run read-only post-hoc frozen-model diagnostic on a copied V2 database and labels."""
    cfg = settings or DetectorSettings()
    policy = load_policy(policy_path)
    limits = FixedLimits(
        cpu_pct=policy.thresholds["cpu_pct"],
        ram_pct=policy.thresholds["ram_pct"],
        disk_pct=policy.thresholds["disk_pct"],
        disk_growth_pct_per_min=policy.thresholds["disk_growth_pct_per_min"],
    )

    repo = SqliteSampleRepository(db_path, read_only=True)
    all_rows = repo.range_scored(0.0, 9_999_999_999.0)

    learning_raw = [r.sample for r in all_rows if r.sample.timestamp < soak_start_ts]
    clean_learning = select_training_samples(learning_raw, cfg.exclusion_margin_s)
    if len(clean_learning) < cfg.min_train_samples:
        raise ValueError(
            f"Need at least {cfg.min_train_samples} clean learning samples, got {len(clean_learning)}"
        )

    bundle = fit_bundle(clean_learning, cfg, trained_at=soak_start_ts)

    eval_rows = [r for r in all_rows if r.sample.timestamp >= soak_start_ts]
    live_replay_rows = [
        ReplaySample(
            sample=r.sample,
            anomaly_score=r.anomaly_score,
            detection_level=r.detection_level,
        )
        for r in eval_rows
    ]
    scores = score_samples(bundle, [r.sample for r in eval_rows])
    frozen_rows = [
        ReplaySample(
            sample=r.sample,
            anomaly_score=float(sc),
            detection_level=max(
                int(score_to_level(float(sc), bundle.lower, bundle.upper)),
                int(limits.level(r.sample)),
            ),
        )
        for r, sc in zip(eval_rows, scores, strict=True)
    ]

    live_dets = replay_stream(live_replay_rows, cfg, limits)
    frozen_dets = replay_stream(frozen_rows, cfg, limits)

    labels = [load_fault_label(p) for p in sorted(labels_dir.glob("*.json"))]
    labels.sort(key=lambda lbl: lbl.onset_ts)

    soak_end_ts = labels[0].onset_ts if labels else None
    live_soak_dets = (
        [d for d in live_dets if d.timestamp < soak_end_ts]
        if soak_end_ts
        else live_dets
    )
    frozen_soak_dets = (
        [d for d in frozen_dets if d.timestamp < soak_end_ts]
        if soak_end_ts
        else frozen_dets
    )
    live_soak = score_soak(live_soak_dets, soak_start_ts, cfg.max_gap_s)
    frozen_soak = score_soak(frozen_soak_dets, soak_start_ts, cfg.max_gap_s)

    live_episodes: list[EpisodeResult] = []
    frozen_episodes: list[EpisodeResult] = []
    for i, lbl in enumerate(labels):
        next_onset = labels[i + 1].onset_ts if i + 1 < len(labels) else None
        ep_in = EpisodeInput(
            run_id=lbl.run_id,
            fault_type=lbl.fault_type,
            onset_ts=lbl.onset_ts,
            end_ts=lbl.end_ts,
        )
        live_episodes.append(score_episode(live_dets, ep_in, cfg.max_gap_s, next_onset))
        frozen_episodes.append(
            score_episode(frozen_dets, ep_in, cfg.max_gap_s, next_onset)
        )

    return DiagnosticReport(
        learning_total_samples=len(learning_raw),
        learning_clean_samples=len(clean_learning),
        frozen_lower=bundle.lower,
        frozen_upper=bundle.upper,
        live_soak=live_soak,
        frozen_soak=frozen_soak,
        live_summary=_summarize_episodes(live_episodes),
        frozen_summary=_summarize_episodes(frozen_episodes),
        live_episodes=live_episodes,
        frozen_episodes=frozen_episodes,
    )


def format_report(report: DiagnosticReport) -> str:
    """Format side-by-side live vs frozen-model report with mandatory post-hoc label."""
    lines = [
        "=== POST-HOC DIAGNOSTIC, not the live result ===",
        (
            f"Learning window: total={report.learning_total_samples}, "
            f"clean={report.learning_clean_samples}, "
            f"frozen_lower={report.frozen_lower:.6f}, frozen_upper={report.frozen_upper:.6f}"
        ),
        "",
        "--- Pre-Episode Soak (side-by-side) ---",
        (
            f"Live:   hours={report.live_soak.hours:.2f} ready={report.live_soak.readys} "
            f"({report.live_soak.readys_per_hour:.4f}/h) opens={report.live_soak.opens} "
            f"({report.live_soak.opens_per_hour:.4f}/h)"
        ),
        (
            f"Frozen: hours={report.frozen_soak.hours:.2f} ready={report.frozen_soak.readys} "
            f"({report.frozen_soak.readys_per_hour:.4f}/h) opens={report.frozen_soak.opens} "
            f"({report.frozen_soak.opens_per_hour:.4f}/h)"
        ),
        "",
        "--- Per-Fault Episodes (Live vs Frozen, valid / detected) ---",
        f"{'Fault':16s} | {'Live (valid, det, any_det)':26s} | {'Frozen (valid, det, any_det)':28s}",
        "-" * 76,
    ]
    for ft in FAULT_ORDER:
        lv = report.live_summary.get(ft, FaultCounts(0, 0, 0, 0))
        fr = report.frozen_summary.get(ft, FaultCounts(0, 0, 0, 0))
        lines.append(
            f"{ft:16s} | "
            f"{f'{lv.valid}/{lv.total} valid, {lv.detected} det ({lv.detected_any} any)':26s} | "
            f"{f'{fr.valid}/{fr.total} valid, {fr.detected} det ({fr.detected_any} any)':28s}"
        )
    lines.append("")
    lines.append("=== POST-HOC DIAGNOSTIC, not the live result ===")
    return "\n".join(lines)


def main() -> None:
    """CLI entrypoint for offline post-hoc V2 diagnostic."""
    parser = argparse.ArgumentParser(description="Post-hoc frozen-model V2 diagnostic")
    parser.add_argument("--db", type=Path, default=Path("evaluation/v2_run/mendro.db"))
    parser.add_argument("--labels", type=Path, default=Path("evaluation/v2_run/labels"))
    parser.add_argument(
        "--policy",
        type=Path,
        default=Path("backend/src/mendro/config/policy.yaml"),
    )
    parser.add_argument("--soak-start", type=float, default=1796649280.0)
    args = parser.parse_args()

    report = run_posthoc_diagnostic(
        db_path=args.db,
        labels_dir=args.labels,
        policy_path=args.policy,
        soak_start_ts=args.soak_start,
    )
    print(format_report(report))


if __name__ == "__main__":
    main()
