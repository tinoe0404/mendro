"""Pure computation, metrics, and aggregation for detection reports.

No I/O, no matplotlib, no network, and no global random state.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from mendro.config.settings import DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.limits import FixedLimits
from mendro.detector.model import ModelBundle, fit_bundle, score_samples, score_to_level
from mendro.detector.ports import Scorer
from mendro.detector.report_replay import ReplaySummary
from mendro.detector.synthetic import (
    FaultLabel,
    SyntheticConfig,
    generate_faulty,
    generate_normal,
)
from mendro.detector.thresholds import Thresholds
from mendro.detector.types import (
    Detection,
    DetectionLevel,
    DetectionSource,
    EventType,
)
from mendro.models import FaultType, Sample

__all__ = [
    "CriterionResult",
    "FaultMetrics",
    "FaultSummary",
    "ModeSummary",
    "NormalMetrics",
    "PrecomputedScorer",
    "Report",
    "ReportConfig",
    "ReportCriteria",
    "SeedRun",
    "SeedSet",
    "Summary",
    "WindowScores",
    "evaluate_criteria",
    "fault_metrics",
    "in_sample_shares",
    "normal_metrics",
    "run_report",
    "run_stream",
    "seeds_for",
    "window_scores",
]

FIVE_FAULTS: tuple[FaultType, ...] = (
    FaultType.DISK_TEMP_FILES,
    FaultType.DISK_LOGS,
    FaultType.MEMORY_LEAK,
    FaultType.SERVICE_DOWN,
    FaultType.CONFIG_ERROR,
)

MODE_MODEL_PLUS_LIMITS = "model_plus_limits"
MODE_LIMITS_ONLY = "limits_only"
REPORT_MODES = (MODE_MODEL_PLUS_LIMITS, MODE_LIMITS_ONLY)


# ---------------------------------------------------------------------------
# Configuration and Seed Sets
# ---------------------------------------------------------------------------


class SeedSet(BaseModel):
    """Deterministic seeds for one evaluation iteration."""

    model_config = ConfigDict(frozen=True)

    train: int
    normal: int
    faults: dict[FaultType, int]

    def control_for(self, fault_type: FaultType) -> int:
        """Return the exact seed used for the control run of this fault."""
        return self.faults[fault_type]


def seeds_for(base_seed: int, i: int) -> SeedSet:
    """Derive distinct deterministic integer seeds for iteration i.

    Uses numpy SeedSequence spawning from base_seed + i * 10_000 to guarantee
    statistical independence across runs and no seed collisions between
    training, held-out normal, and each of the five fault shapes. The control
    run for each fault intentionally shares that fault's exact seed.
    """
    parent = np.random.SeedSequence(base_seed + i * 10_000)
    children = parent.spawn(7)
    train_seed = int(children[0].generate_state(1)[0])
    normal_seed = int(children[1].generate_state(1)[0])
    fault_seeds = {
        ft: int(children[2 + idx].generate_state(1)[0]) for idx, ft in enumerate(FIVE_FAULTS)
    }
    return SeedSet(train=train_seed, normal=normal_seed, faults=fault_seeds)


class ReportConfig(BaseModel):
    """Configuration controlling synthetic detection report generation."""

    model_config = ConfigDict(frozen=True)

    seeds: int = Field(default=5, ge=1)
    train_samples: int = Field(default=17_280)
    normal_samples: int = Field(default=120_960)
    fault_samples: int = Field(default=3_000)
    fault_onset_index: int = Field(default=1_000)
    fault_duration_samples: int = Field(default=1_000)
    base_seed: int = Field(default=1234)
    interval_s: float = Field(default=5.0)
    replay_seeds: int = Field(default=2, ge=0)
    detector_settings: DetectorSettings = Field(default_factory=DetectorSettings)

    @model_validator(mode="after")
    def validate_bounds(self) -> ReportConfig:
        if self.fault_onset_index + self.fault_duration_samples >= self.fault_samples:
            msg = (
                f"onset ({self.fault_onset_index}) + duration "
                f"({self.fault_duration_samples}) must be less than "
                f"fault_samples ({self.fault_samples}); a recovery tail must exist"
            )
            raise ValueError(msg)
        if self.train_samples < self.detector_settings.min_train_samples:
            raise ValueError(
                f"train_samples ({self.train_samples}) must be >= min_train_samples "
                f"({self.detector_settings.min_train_samples})"
            )
        if self.normal_samples < 1_000:
            raise ValueError(f"normal_samples ({self.normal_samples}) must be at least 1,000")
        return self


# ---------------------------------------------------------------------------
# Precomputed Scorer
# ---------------------------------------------------------------------------


class PrecomputedScorer:
    """Scorer adapter backed by batch-evaluated anomaly scores.

    Scoring one sample at a time with 200 IsolationForest trees is slow, and
    Prompt D4 proved score_sample(x) equals score_samples([x])[0] bit-for-bit.
    This class precomputes scores in vectorised form once per series and serves
    them during stream execution, satisfying the Scorer protocol.
    """

    def __init__(
        self,
        thresholds: Thresholds,
        trained_at: float,
        scores: Mapping[float, float],
    ) -> None:
        self._thresholds = thresholds
        self._trained_at = trained_at
        self._scores = dict(scores)

    @property
    def thresholds(self) -> Thresholds:
        return self._thresholds

    @property
    def trained_at(self) -> float:
        return self._trained_at

    def score_sample(self, sample: Sample) -> float:
        ts = sample.timestamp
        if ts not in self._scores:
            raise ValueError(f"unknown timestamp {ts} for precomputed score")
        return self._scores[ts]


def run_stream(
    samples: Sequence[Sample],
    scorer: Scorer | None,
    limits: FixedLimits,
    settings: DetectorSettings,
) -> list[Detection]:
    """Execute a stream of samples through a fresh Detector."""
    detector = Detector.from_settings(settings=settings, limits=limits, scorer=scorer)
    return [detector.observe(s) for s in samples]


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


class WindowScores(BaseModel):
    """Anomaly score statistics inside a specific evaluation window."""

    model_config = ConfigDict(frozen=True)

    median: float
    p95: float
    max_score: float
    above_lower_share: float
    above_upper_share: float


def window_scores(
    scores: Sequence[float] | np.ndarray[Any, Any],
    label: FaultLabel,
    timestamps: Sequence[float],
    thresholds: Thresholds,
) -> WindowScores:
    """Compute score saturation metrics inside the half-open fault window [onset_ts, end_ts).

    Computed purely from the MODEL scores alone, ignoring fixed limits.
    """
    in_window: list[float] = [
        sc for ts, sc in zip(timestamps, scores, strict=True) if label.onset_ts <= ts < label.end_ts
    ]
    if not in_window:
        return WindowScores(
            median=0.0,
            p95=0.0,
            max_score=0.0,
            above_lower_share=0.0,
            above_upper_share=0.0,
        )

    arr = np.asarray(in_window, dtype=np.float64)
    med = float(np.median(arr))
    p95 = float(np.percentile(arr, 95))
    max_sc = float(np.max(arr))

    lower_cnt = sum(
        1
        for sc in in_window
        if score_to_level(sc, thresholds.lower, thresholds.upper) >= DetectionLevel.LOWER
    )
    upper_cnt = sum(
        1
        for sc in in_window
        if score_to_level(sc, thresholds.lower, thresholds.upper) == DetectionLevel.UPPER
    )
    n = len(in_window)
    return WindowScores(
        median=med,
        p95=p95,
        max_score=max_sc,
        above_lower_share=lower_cnt / n,
        above_upper_share=upper_cnt / n,
    )


class FaultMetrics(BaseModel):
    """Evaluation metrics for a single fault episode against its control."""

    model_config = ConfigDict(frozen=True)

    ready_raw: bool
    control_ready_in_window: bool
    detected: bool
    time_to_ready_s: float | None
    time_to_open_s: float | None
    ready_source: DetectionSource | None
    recovered: bool
    model_share: float | None


def fault_metrics(
    detections: Sequence[Detection],
    control_detections: Sequence[Detection],
    label: FaultLabel,
) -> FaultMetrics:
    """Compute detection and attribution metrics comparing fault run with control."""
    onset = label.onset_ts
    end = label.end_ts

    # 1. Fault READY inside window
    first_ready_ts: float | None = None
    ready_source: DetectionSource | None = None
    for d in detections:
        for ev in d.events:
            if ev.type == EventType.READY_FOR_PLANNING and onset <= ev.timestamp < end:
                if first_ready_ts is None:
                    first_ready_ts = ev.timestamp
                    ready_source = d.source
                break
    ready_raw = first_ready_ts is not None

    # 2. Control READY inside window
    control_ready = False
    for cd in control_detections:
        for ev in cd.events:
            if ev.type == EventType.READY_FOR_PLANNING and onset <= ev.timestamp < end:
                control_ready = True
                break
        if control_ready:
            break

    # 3. Attributable detection
    detected = ready_raw and not control_ready

    # 4. Latencies
    time_to_ready = (first_ready_ts - onset) if first_ready_ts is not None else None

    # time_to_open_s: first detection inside window with incident_open True minus onset_ts.
    # If already open at onset sample, 0.0.
    time_to_open: float | None = None
    window_dets = [d for d in detections if onset <= d.timestamp < end]
    if window_dets:
        if window_dets[0].incident_open:
            time_to_open = 0.0
        else:
            for d in window_dets[1:]:
                if d.incident_open:
                    time_to_open = d.timestamp - onset
                    break

    # 5. Recovered
    recovered = bool(detections) and not detections[-1].incident_open

    # 6. Model share inside window
    non_normal_window = [d for d in window_dets if d.level > DetectionLevel.NORMAL]
    if non_normal_window:
        model_cnt = sum(1 for d in non_normal_window if d.source == DetectionSource.MODEL)
        model_share: float | None = model_cnt / len(non_normal_window)
    else:
        model_share = None

    return FaultMetrics(
        ready_raw=ready_raw,
        control_ready_in_window=control_ready,
        detected=detected,
        time_to_ready_s=time_to_ready,
        time_to_open_s=time_to_open,
        ready_source=ready_source,
        recovered=recovered,
        model_share=model_share,
    )


class NormalMetrics(BaseModel):
    """False alarm and baseline behavior metrics over a normal run."""

    model_config = ConfigDict(frozen=True)

    hours: float
    opens: int
    readys: int
    opens_per_hour: float
    readys_per_hour: float
    above_lower_share: float
    above_upper_share: float
    model_share: float | None
    readys_by_limit: int
    readys_by_model: int


def normal_metrics(detections: Sequence[Detection], interval_s: float) -> NormalMetrics:
    """Compute false alarm metrics and event distributions over normal data."""
    n = len(detections)
    hours = (n * interval_s) / 3600.0 if n > 0 else 0.0

    opens = 0
    readys = 0
    readys_by_limit = 0
    readys_by_model = 0

    for d in detections:
        for ev in d.events:
            if ev.type == EventType.OPENED:
                opens += 1
            elif ev.type == EventType.READY_FOR_PLANNING:
                readys += 1
                if d.source == DetectionSource.LIMIT:
                    readys_by_limit += 1
                elif d.source == DetectionSource.MODEL:
                    readys_by_model += 1

    opens_per_hour = opens / hours if hours > 0 else 0.0
    readys_per_hour = readys / hours if hours > 0 else 0.0

    lower_cnt = sum(1 for d in detections if d.level >= DetectionLevel.LOWER)
    upper_cnt = sum(1 for d in detections if d.level == DetectionLevel.UPPER)
    above_lower = lower_cnt / n if n > 0 else 0.0
    above_upper = upper_cnt / n if n > 0 else 0.0

    non_normal = [d for d in detections if d.level > DetectionLevel.NORMAL]
    if non_normal:
        m_cnt = sum(1 for d in non_normal if d.source == DetectionSource.MODEL)
        model_share: float | None = m_cnt / len(non_normal)
    else:
        model_share = None

    return NormalMetrics(
        hours=hours,
        opens=opens,
        readys=readys,
        opens_per_hour=opens_per_hour,
        readys_per_hour=readys_per_hour,
        above_lower_share=above_lower,
        above_upper_share=above_upper,
        model_share=model_share,
        readys_by_limit=readys_by_limit,
        readys_by_model=readys_by_model,
    )


def in_sample_shares(bundle: ModelBundle, samples: Sequence[Sample]) -> tuple[float, float]:
    """Calculate in-sample shares of scores exceeding calibrated thresholds."""
    scores = score_samples(bundle, samples)
    if len(scores) == 0:
        return 0.0, 0.0
    lower_cnt = sum(
        1 for sc in scores if score_to_level(sc, bundle.lower, bundle.upper) >= DetectionLevel.LOWER
    )
    upper_cnt = sum(
        1 for sc in scores if score_to_level(sc, bundle.lower, bundle.upper) == DetectionLevel.UPPER
    )
    n = len(scores)
    return lower_cnt / n, upper_cnt / n


# ---------------------------------------------------------------------------
# Report Data Containers & Summary
# ---------------------------------------------------------------------------


class SeedRun(BaseModel):
    """Raw data and metrics produced for one evaluation seed."""

    model_config = ConfigDict(frozen=True)

    seed_index: int
    train_shares: tuple[float, float]
    thresholds: Thresholds
    normal: dict[str, NormalMetrics]
    faults: dict[FaultType, dict[str, FaultMetrics]]
    saturation: dict[FaultType, dict[str, WindowScores]]


class FaultSummary(BaseModel):
    """Aggregated detection metrics for a single fault type across all seeds."""

    model_config = ConfigDict(frozen=True)

    detection_rate: float
    raw_ready_rate: float
    ready_source_counts: dict[str, int]
    time_to_open_min: float | None
    time_to_open_median: float | None
    time_to_open_max: float | None
    time_to_ready_min: float | None
    time_to_ready_median: float | None
    time_to_ready_max: float | None
    fault_median_score: float
    fault_p95_score: float
    fault_above_lower: float
    fault_above_upper: float
    control_median_score: float
    control_p95_score: float
    control_above_lower: float
    control_above_upper: float


class ModeSummary(BaseModel):
    """Aggregated baseline metrics for an operating mode across all seeds."""

    model_config = ConfigDict(frozen=True)

    mean_opens_per_hour: float
    max_opens_per_hour: float
    mean_readys_per_hour: float
    max_readys_per_hour: float
    mean_in_sample_above_lower: float
    mean_in_sample_above_upper: float
    mean_held_out_above_lower: float
    mean_held_out_above_upper: float
    mean_model_share: float | None
    mean_lower_threshold: float
    mean_upper_threshold: float
    total_readys_by_limit: int
    total_readys_by_model: int


class Summary(BaseModel):
    """Aggregated summary of an entire multi-seed detection report."""

    model_config = ConfigDict(frozen=True)

    faults: dict[FaultType, dict[str, FaultSummary]]
    modes: dict[str, ModeSummary]


class FigureArtifact(BaseModel):
    """Figure plotting data captured for seed 0."""

    model_config = ConfigDict(frozen=True)

    fault_type: FaultType
    timestamps: list[float]
    fault_scores: list[float]
    control_scores: list[float]
    lower_threshold: float
    upper_threshold: float
    onset_ts: float
    end_ts: float
    incident_spans: list[tuple[float, float]]
    ready_markers: list[tuple[float, float, str]]  # (ts, score, source_name)
    seed_index: int = 0
    outcome: str = ""
    time_to_open_s: float | None = None
    source: str = ""
    opened_markers: list[tuple[float, float, str]] = Field(default_factory=list)
    metric_name: str = ""
    metric_values: list[float] = Field(default_factory=list)
    metric_limit: float | None = None


class Report(BaseModel):
    """Complete frozen report containing configuration, runs, and summary."""

    model_config = ConfigDict(frozen=True)

    config: ReportConfig
    limits: FixedLimits
    seed_runs: list[SeedRun]
    thresholds: list[Thresholds]
    summary: Summary
    figure_artifacts: list[FigureArtifact] = Field(default_factory=list)
    replay: ReplaySummary | None = None


def _aggregate_summary(seed_runs: list[SeedRun]) -> Summary:
    """Aggregate per-seed runs into a unified Summary."""
    n_seeds = len(seed_runs)
    if n_seeds == 0:
        raise ValueError("seed_runs cannot be empty")

    fault_summaries: dict[FaultType, dict[str, FaultSummary]] = {ft: {} for ft in FIVE_FAULTS}

    for ft in FIVE_FAULTS:
        for mode in REPORT_MODES:
            detected_cnt = sum(1 for r in seed_runs if r.faults[ft][mode].detected)
            ready_raw_cnt = sum(1 for r in seed_runs if r.faults[ft][mode].ready_raw)

            source_counts: dict[str, int] = {
                DetectionSource.MODEL.value: 0,
                DetectionSource.LIMIT.value: 0,
                "none": 0,
            }
            for r in seed_runs:
                src = r.faults[ft][mode].ready_source
                if src is not None:
                    source_counts[src.value] += 1
                else:
                    source_counts["none"] += 1

            t_open_vals: list[float] = [
                val for r in seed_runs if (val := r.faults[ft][mode].time_to_open_s) is not None
            ]
            t_ready_vals: list[float] = [
                val for r in seed_runs if (val := r.faults[ft][mode].time_to_ready_s) is not None
            ]

            t_open_min = float(min(t_open_vals)) if t_open_vals else None
            t_open_med = float(np.median(t_open_vals)) if t_open_vals else None
            t_open_max = float(max(t_open_vals)) if t_open_vals else None

            t_ready_min = float(min(t_ready_vals)) if t_ready_vals else None
            t_ready_med = float(np.median(t_ready_vals)) if t_ready_vals else None
            t_ready_max = float(max(t_ready_vals)) if t_ready_vals else None

            # Window score medians across seeds (model scores)
            f_meds = [r.saturation[ft]["fault"].median for r in seed_runs]
            f_p95s = [r.saturation[ft]["fault"].p95 for r in seed_runs]
            f_lows = [r.saturation[ft]["fault"].above_lower_share for r in seed_runs]
            f_upps = [r.saturation[ft]["fault"].above_upper_share for r in seed_runs]

            c_meds = [r.saturation[ft]["control"].median for r in seed_runs]
            c_p95s = [r.saturation[ft]["control"].p95 for r in seed_runs]
            c_lows = [r.saturation[ft]["control"].above_lower_share for r in seed_runs]
            c_upps = [r.saturation[ft]["control"].above_upper_share for r in seed_runs]

            fault_summaries[ft][mode] = FaultSummary(
                detection_rate=detected_cnt / n_seeds,
                raw_ready_rate=ready_raw_cnt / n_seeds,
                ready_source_counts=source_counts,
                time_to_open_min=t_open_min,
                time_to_open_median=t_open_med,
                time_to_open_max=t_open_max,
                time_to_ready_min=t_ready_min,
                time_to_ready_median=t_ready_med,
                time_to_ready_max=t_ready_max,
                fault_median_score=float(np.median(f_meds)),
                fault_p95_score=float(np.median(f_p95s)),
                fault_above_lower=float(np.median(f_lows)),
                fault_above_upper=float(np.median(f_upps)),
                control_median_score=float(np.median(c_meds)),
                control_p95_score=float(np.median(c_p95s)),
                control_above_lower=float(np.median(c_lows)),
                control_above_upper=float(np.median(c_upps)),
            )

    mode_summaries: dict[str, ModeSummary] = {}
    for mode in REPORT_MODES:
        opens_h = [r.normal[mode].opens_per_hour for r in seed_runs]
        readys_h = [r.normal[mode].readys_per_hour for r in seed_runs]
        held_low = [r.normal[mode].above_lower_share for r in seed_runs]
        held_upp = [r.normal[mode].above_upper_share for r in seed_runs]
        m_shares: list[float] = [
            val for r in seed_runs if (val := r.normal[mode].model_share) is not None
        ]

        in_low = [r.train_shares[0] for r in seed_runs]
        in_upp = [r.train_shares[1] for r in seed_runs]
        thresh_low = [r.thresholds.lower for r in seed_runs]
        thresh_upp = [r.thresholds.upper for r in seed_runs]

        total_r_limit = sum(r.normal[mode].readys_by_limit for r in seed_runs)
        total_r_model = sum(r.normal[mode].readys_by_model for r in seed_runs)

        mode_summaries[mode] = ModeSummary(
            mean_opens_per_hour=float(np.mean(opens_h)),
            max_opens_per_hour=float(max(opens_h)),
            mean_readys_per_hour=float(np.mean(readys_h)),
            max_readys_per_hour=float(max(readys_h)),
            mean_in_sample_above_lower=float(np.mean(in_low)),
            mean_in_sample_above_upper=float(np.mean(in_upp)),
            mean_held_out_above_lower=float(np.mean(held_low)),
            mean_held_out_above_upper=float(np.mean(held_upp)),
            mean_model_share=float(np.mean(m_shares)) if m_shares else None,
            mean_lower_threshold=float(np.mean(thresh_low)),
            mean_upper_threshold=float(np.mean(thresh_upp)),
            total_readys_by_limit=total_r_limit,
            total_readys_by_model=total_r_model,
        )

    return Summary(faults=fault_summaries, modes=mode_summaries)


# ---------------------------------------------------------------------------
# Report Engine Execution
# ---------------------------------------------------------------------------


def run_report(config: ReportConfig, limits: FixedLimits) -> Report:
    """Execute the full multi-seed detection report and return a frozen Report."""
    seed_runs: list[SeedRun] = []
    thresholds_list: list[Thresholds] = []
    figure_artifacts: list[FigureArtifact] = []

    for i in range(config.seeds):
        seeds = seeds_for(config.base_seed, i)

        # 1. Training
        train_cfg = SyntheticConfig(seed=seeds.train, interval_s=config.interval_s)
        train_samples = generate_normal(config.train_samples, config=train_cfg)

        # Trained_at derived from series start (pure determinism)
        trained_at = train_samples[0].timestamp
        bundle = fit_bundle(
            train_samples,
            config.detector_settings,
            trained_at=trained_at,
        )
        thresholds_list.append(bundle.thresholds)
        train_shares = in_sample_shares(bundle, train_samples)

        # 2. Held-out normal run
        norm_cfg = SyntheticConfig(seed=seeds.normal, interval_s=config.interval_s)
        norm_samples = generate_normal(config.normal_samples, config=norm_cfg)

        norm_scores = score_samples(bundle, norm_samples)
        norm_score_map = {
            s.timestamp: float(sc) for s, sc in zip(norm_samples, norm_scores, strict=True)
        }
        norm_scorer = PrecomputedScorer(bundle.thresholds, trained_at, norm_score_map)

        norm_dets_model = run_stream(norm_samples, norm_scorer, limits, config.detector_settings)
        norm_dets_limits = run_stream(norm_samples, None, limits, config.detector_settings)

        normal_metrics_map = {
            MODE_MODEL_PLUS_LIMITS: normal_metrics(norm_dets_model, config.interval_s),
            MODE_LIMITS_ONLY: normal_metrics(norm_dets_limits, config.interval_s),
        }

        # 3. Fault evaluations
        fault_metrics_map: dict[FaultType, dict[str, FaultMetrics]] = {}
        saturation_map: dict[FaultType, dict[str, WindowScores]] = {}

        for ft in FIVE_FAULTS:
            fault_seed = seeds.faults[ft]
            fault_cfg = SyntheticConfig(seed=fault_seed, interval_s=config.interval_s)

            labelled = generate_faulty(
                ft,
                n_samples=config.fault_samples,
                onset_index=config.fault_onset_index,
                duration_samples=config.fault_duration_samples,
                config=fault_cfg,
            )
            fault_samples = labelled.samples
            label = labelled.label
            if label is None:
                raise ValueError(f"LabelledSeries for fault {ft} must have a label")
            ctrl_samples = generate_normal(config.fault_samples, config=fault_cfg)

            f_scores = score_samples(bundle, fault_samples)
            c_scores = score_samples(bundle, ctrl_samples)

            f_score_map = {
                s.timestamp: float(sc) for s, sc in zip(fault_samples, f_scores, strict=True)
            }
            c_score_map = {
                s.timestamp: float(sc) for s, sc in zip(ctrl_samples, c_scores, strict=True)
            }

            f_scorer = PrecomputedScorer(bundle.thresholds, trained_at, f_score_map)
            c_scorer = PrecomputedScorer(bundle.thresholds, trained_at, c_score_map)

            f_dets_model = run_stream(fault_samples, f_scorer, limits, config.detector_settings)
            f_dets_limits = run_stream(fault_samples, None, limits, config.detector_settings)

            c_dets_model = run_stream(ctrl_samples, c_scorer, limits, config.detector_settings)
            c_dets_limits = run_stream(ctrl_samples, None, limits, config.detector_settings)

            fault_metrics_map[ft] = {
                MODE_MODEL_PLUS_LIMITS: fault_metrics(f_dets_model, c_dets_model, label),
                MODE_LIMITS_ONLY: fault_metrics(f_dets_limits, c_dets_limits, label),
            }

            f_ts = [s.timestamp for s in fault_samples]
            c_ts = [s.timestamp for s in ctrl_samples]

            saturation_map[ft] = {
                "fault": window_scores(f_scores, label, f_ts, bundle.thresholds),
                "control": window_scores(c_scores, label, c_ts, bundle.thresholds),
            }

            # Capture seed 0 plotting artifact for figures
            if i == 0:
                # Extract incident spans
                incident_spans: list[tuple[float, float]] = []
                span_start: float | None = None
                for d in f_dets_model:
                    if d.incident_open and span_start is None:
                        span_start = d.timestamp
                    elif not d.incident_open and span_start is not None:
                        incident_spans.append((span_start, d.timestamp))
                        span_start = None
                if span_start is not None and f_dets_model:
                    incident_spans.append((span_start, f_dets_model[-1].timestamp))

                # Extract OPENED and READY markers
                opened_markers: list[tuple[float, float, str]] = []
                ready_markers: list[tuple[float, float, str]] = []
                for d in f_dets_model:
                    for ev in d.events:
                        score_val = d.score if d.score is not None else 0.0
                        if ev.type == EventType.OPENED:
                            opened_markers.append((ev.timestamp, score_val, d.source.value))
                        elif ev.type == EventType.READY_FOR_PLANNING:
                            ready_markers.append((ev.timestamp, score_val, d.source.value))

                fm_model = fault_metrics_map[ft][MODE_MODEL_PLUS_LIMITS]
                outcome = (
                    "ATTRIBUTABLE"
                    if fm_model.detected
                    else (
                        "CONTROL_COINCIDENCE"
                        if fm_model.control_ready_in_window and fm_model.ready_raw
                        else "MISSED"
                    )
                )
                source_str = fm_model.ready_source.value if fm_model.ready_source else "none"

                if ft in (FaultType.DISK_TEMP_FILES, FaultType.DISK_LOGS):
                    m_name = "Disk Used (%)"
                    m_vals = [float(s.disk_pct) for s in fault_samples]
                    m_lim = limits.disk_pct
                elif ft == FaultType.MEMORY_LEAK:
                    m_name = "RAM Used (%)"
                    m_vals = [float(s.ram_pct) for s in fault_samples]
                    m_lim = limits.ram_pct
                else:
                    m_name = "CPU Used (%)"
                    m_vals = [float(s.cpu_pct) for s in fault_samples]
                    m_lim = limits.cpu_pct

                figure_artifacts.append(
                    FigureArtifact(
                        fault_type=ft,
                        timestamps=f_ts,
                        fault_scores=[float(x) for x in f_scores],
                        control_scores=[float(x) for x in c_scores],
                        lower_threshold=bundle.lower,
                        upper_threshold=bundle.upper,
                        onset_ts=label.onset_ts,
                        end_ts=label.end_ts,
                        incident_spans=incident_spans,
                        ready_markers=ready_markers,
                        seed_index=i,
                        outcome=outcome,
                        time_to_open_s=fm_model.time_to_open_s,
                        source=source_str,
                        opened_markers=opened_markers,
                        metric_name=m_name,
                        metric_values=m_vals,
                        metric_limit=m_lim,
                    )
                )

        seed_runs.append(
            SeedRun(
                seed_index=i,
                train_shares=train_shares,
                thresholds=bundle.thresholds,
                normal=normal_metrics_map,
                faults=fault_metrics_map,
                saturation=saturation_map,
            )
        )

    summary = _aggregate_summary(seed_runs)

    replay_summary = None
    if config.replay_seeds > 0:
        from mendro.detector.report_replay import run_replay

        replay_summary = run_replay(config, limits)

    return Report(
        config=config,
        limits=limits,
        seed_runs=seed_runs,
        thresholds=thresholds_list,
        summary=summary,
        figure_artifacts=figure_artifacts,
        replay=replay_summary,
    )


# ---------------------------------------------------------------------------
# Criteria Evaluation
# ---------------------------------------------------------------------------


class ReportCriteria(BaseModel):
    """Optional evaluation thresholds for gate assessment."""

    model_config = ConfigDict(frozen=True)

    min_detection_rate: float | None = None
    required_faults: tuple[FaultType, ...] | None = None
    max_false_ready_per_hour: float | None = None
    max_false_open_per_hour: float | None = None

    @model_validator(mode="after")
    def validate_rules(self) -> ReportCriteria:
        if self.min_detection_rate is not None and not (0.0 <= self.min_detection_rate <= 1.0):
            raise ValueError("min_detection_rate must be between 0.0 and 1.0")
        if self.max_false_ready_per_hour is not None and self.max_false_ready_per_hour < 0.0:
            raise ValueError("max_false_ready_per_hour must be non-negative")
        if self.max_false_open_per_hour is not None and self.max_false_open_per_hour < 0.0:
            raise ValueError("max_false_open_per_hour must be non-negative")
        return self


class CriterionResult(BaseModel):
    """Result of evaluating one acceptance criterion."""

    model_config = ConfigDict(frozen=True)

    name: str
    passed: bool
    observed: float
    limit: float
    source: str = "static"


def evaluate_criteria(
    summary: Summary,
    criteria: ReportCriteria,
    replay: ReplaySummary | None = None,
) -> list[CriterionResult]:
    """Evaluate summary metrics against provided criteria for model_plus_limits mode."""
    results: list[CriterionResult] = []

    # 1. Detection rate check (uses lowest attributable detection rate among required faults)
    if criteria.min_detection_rate is not None:
        target_faults = (
            criteria.required_faults if criteria.required_faults is not None else FIVE_FAULTS
        )
        rates = [summary.faults[ft][MODE_MODEL_PLUS_LIMITS].detection_rate for ft in target_faults]
        min_rate = float(min(rates)) if rates else 0.0
        passed = min_rate >= criteria.min_detection_rate
        results.append(
            CriterionResult(
                name="min_detection_rate",
                passed=passed,
                observed=min_rate,
                limit=criteria.min_detection_rate,
                source="faults",
            )
        )

    mode_sum = summary.modes[MODE_MODEL_PLUS_LIMITS]

    # 2. False READY per hour (uses worst seed = max)
    if criteria.max_false_ready_per_hour is not None:
        if replay is not None and replay.seeds:
            observed_ready = replay.worst_readys_per_hour
            source_ready = "replay"
        else:
            observed_ready = mode_sum.max_readys_per_hour
            source_ready = "static"
        passed_ready = observed_ready <= criteria.max_false_ready_per_hour
        results.append(
            CriterionResult(
                name="max_false_ready_per_hour",
                passed=passed_ready,
                observed=observed_ready,
                limit=criteria.max_false_ready_per_hour,
                source=source_ready,
            )
        )

    # 3. False OPEN per hour (uses worst seed = max)
    if criteria.max_false_open_per_hour is not None:
        if replay is not None and replay.seeds:
            observed_open = replay.worst_opens_per_hour
            source_open = "replay"
        else:
            observed_open = mode_sum.max_opens_per_hour
            source_open = "static"
        passed_open = observed_open <= criteria.max_false_open_per_hour
        results.append(
            CriterionResult(
                name="max_false_open_per_hour",
                passed=passed_open,
                observed=observed_open,
                limit=criteria.max_false_open_per_hour,
                source=source_open,
            )
        )

    return results
