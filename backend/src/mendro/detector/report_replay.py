"""Retrain-aware replay engine for detection evaluation reports.

Simulates live detector deployment over held-out normal workloads:
- Cold start limits-only until min_train_samples exist.
- Periodic model retraining every retrain_interval_s on trailing train_window_s.
- Clean training sample selection with exclusion_margin_s around confirmed incidents.
- Batch-scoring of each interval between retrains.
- Tracking of opens, READY events, flagged samples, and retrain starvation.

Pure computation: no I/O, no matplotlib, no network, and reproducible with SeedSet.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from mendro.detector.detector import Detector
from mendro.detector.limits import FixedLimits
from mendro.detector.model import ModelBundle, fit_bundle, score_samples
from mendro.detector.retrain import select_training_samples
from mendro.detector.synthetic import SyntheticConfig, generate_normal
from mendro.detector.types import EventType
from mendro.models import Sample

if TYPE_CHECKING:
    from mendro.detector.report import ReportConfig

__all__ = [
    "ReplayDayMetrics",
    "ReplaySeedResult",
    "ReplaySummary",
    "run_replay",
]


class ReplayDayMetrics(BaseModel):
    """Metrics for one 24-hour day within a replay run."""

    model_config = ConfigDict(frozen=True)

    day: int
    opens: int
    readys: int
    flagged: int
    total_samples: int

    @property
    def flagged_share(self) -> float:
        return self.flagged / self.total_samples if self.total_samples > 0 else 0.0


class ReplaySeedResult(BaseModel):
    """Metrics for one seed evaluated under retrain-aware replay."""

    model_config = ConfigDict(frozen=True)

    seed_index: int
    hours: float
    total_samples: int
    retrains_attempted: int
    retrains_succeeded: int
    retrains_starved: int
    opens: int
    readys: int
    opens_per_hour: float
    readys_per_hour: float
    flagged_share: float
    final_lower_threshold: float | None = None
    final_upper_threshold: float | None = None
    days: list[ReplayDayMetrics] = Field(default_factory=list)


class ReplaySummary(BaseModel):
    """Aggregated summary of retrain-aware replay across all evaluated seeds."""

    model_config = ConfigDict(frozen=True)

    seeds: list[ReplaySeedResult]
    worst_opens_per_hour: float
    mean_opens_per_hour: float
    worst_readys_per_hour: float
    mean_readys_per_hour: float
    total_starved: int
    total_succeeded: int


def run_replay(config: ReportConfig, limits: FixedLimits) -> ReplaySummary:
    """Execute retrain-aware replay across config.replay_seeds.

    Args:
        config: Report configuration containing detector settings, sample counts, intervals.
        limits: Fixed policy threshold limits.

    Returns:
        ReplaySummary: Aggregated replay metrics.
    """
    from mendro.detector.report import PrecomputedScorer, seeds_for

    if config.replay_seeds <= 0:
        return ReplaySummary(
            seeds=[],
            worst_opens_per_hour=0.0,
            mean_opens_per_hour=0.0,
            worst_readys_per_hour=0.0,
            mean_readys_per_hour=0.0,
            total_starved=0,
            total_succeeded=0,
        )

    det_settings = config.detector_settings
    interval_s = config.interval_s
    retrain_interval_s = det_settings.retrain_interval_s
    samples_per_interval = max(1, int(round(retrain_interval_s / interval_s)))
    samples_per_day = max(1, int(round(86400.0 / interval_s)))

    seed_results: list[ReplaySeedResult] = []

    for s_idx in range(config.replay_seeds):
        seeds = seeds_for(config.base_seed, s_idx)
        norm_cfg = SyntheticConfig(seed=seeds.normal, interval_s=interval_s)
        raw_samples = generate_normal(config.normal_samples, config=norm_cfg)

        total_samples = len(raw_samples)
        hours = (total_samples * interval_s) / 3600.0

        detector = Detector.from_settings(det_settings, limits, scorer=None)
        history: list[Sample] = []
        active_bundle: ModelBundle | None = None

        retrains_attempted = 0
        retrains_succeeded = 0
        retrains_starved = 0
        total_opens = 0
        total_readys = 0
        total_flagged = 0

        # Day tracking
        n_days = max(1, math.ceil(total_samples / samples_per_day))
        day_opens = [0] * n_days
        day_readys = [0] * n_days
        day_flagged = [0] * n_days
        day_counts = [0] * n_days

        n_intervals = math.ceil(total_samples / samples_per_interval)

        for int_idx in range(n_intervals):
            start_i = int_idx * samples_per_interval
            end_i = min(start_i + samples_per_interval, total_samples)
            interval_raw = raw_samples[start_i:end_i]
            if not interval_raw:
                continue

            current_time = interval_raw[0].timestamp

            # 1. Attempt retraining before observing next interval
            cutoff_ts = current_time - det_settings.train_window_s
            window_samples = [s for s in history if s.timestamp >= cutoff_ts]
            clean_samples = select_training_samples(window_samples, det_settings.exclusion_margin_s)

            if len(clean_samples) < det_settings.min_train_samples:
                if active_bundle is not None:
                    # Model exists but insufficient clean samples -> starvation
                    retrains_attempted += 1
                    retrains_starved += 1
            else:
                retrains_attempted += 1
                retrains_succeeded += 1
                active_bundle = fit_bundle(clean_samples, det_settings, trained_at=current_time)

            # 2. Batch score interval if model exists
            if active_bundle is not None:
                interval_scores = score_samples(active_bundle, interval_raw)
                score_map = {
                    s.timestamp: float(sc)
                    for s, sc in zip(interval_raw, interval_scores, strict=True)
                }
                interval_scorer = PrecomputedScorer(
                    active_bundle.thresholds, active_bundle.trained_at, score_map
                )
                detector.swap_bundle(interval_scorer)

            # 3. Observe each sample sequentially
            for sample_idx_in_interval, raw_s in enumerate(interval_raw):
                global_idx = start_i + sample_idx_in_interval
                d_idx = min(global_idx // samples_per_day, n_days - 1)
                day_counts[d_idx] += 1

                # Sample's during_incident flag reflects detector state BEFORE observing it
                flag = detector.incident_confirmed
                sample_with_flag = raw_s.model_copy(update={"during_incident": flag})
                history.append(sample_with_flag)

                if flag:
                    total_flagged += 1
                    day_flagged[d_idx] += 1

                det = detector.observe(sample_with_flag)
                for ev in det.events:
                    if ev.type == EventType.OPENED:
                        total_opens += 1
                        day_opens[d_idx] += 1
                    elif ev.type == EventType.READY_FOR_PLANNING:
                        total_readys += 1
                        day_readys[d_idx] += 1

        days_list = [
            ReplayDayMetrics(
                day=d,
                opens=day_opens[d],
                readys=day_readys[d],
                flagged=day_flagged[d],
                total_samples=day_counts[d],
            )
            for d in range(n_days)
        ]

        opens_per_hour = total_opens / hours if hours > 0 else 0.0
        readys_per_hour = total_readys / hours if hours > 0 else 0.0
        flagged_share = total_flagged / total_samples if total_samples > 0 else 0.0

        final_lower = active_bundle.lower if active_bundle is not None else None
        final_upper = active_bundle.upper if active_bundle is not None else None

        seed_results.append(
            ReplaySeedResult(
                seed_index=s_idx,
                hours=hours,
                total_samples=total_samples,
                retrains_attempted=retrains_attempted,
                retrains_succeeded=retrains_succeeded,
                retrains_starved=retrains_starved,
                opens=total_opens,
                readys=total_readys,
                opens_per_hour=opens_per_hour,
                readys_per_hour=readys_per_hour,
                flagged_share=flagged_share,
                final_lower_threshold=final_lower,
                final_upper_threshold=final_upper,
                days=days_list,
            )
        )

    worst_opens = max(s.opens_per_hour for s in seed_results)
    mean_opens = sum(s.opens_per_hour for s in seed_results) / len(seed_results)
    worst_readys = max(s.readys_per_hour for s in seed_results)
    mean_readys = sum(s.readys_per_hour for s in seed_results) / len(seed_results)
    total_starved = sum(s.retrains_starved for s in seed_results)
    total_succeeded = sum(s.retrains_succeeded for s in seed_results)

    return ReplaySummary(
        seeds=seed_results,
        worst_opens_per_hour=worst_opens,
        mean_opens_per_hour=mean_opens,
        worst_readys_per_hour=worst_readys,
        mean_readys_per_hour=mean_readys,
        total_starved=total_starved,
        total_succeeded=total_succeeded,
    )
