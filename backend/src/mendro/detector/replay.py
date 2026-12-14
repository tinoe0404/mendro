"""Pure replay and live-run scoring logic (no I/O, no storage/collector imports)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.tracker import IncidentTracker
from mendro.detector.types import (
    DetectionLevel,
    DetectionMode,
    DetectionSource,
    EventType,
    IncidentEvent,
)
from mendro.models.core import Sample

__all__ = [
    "BASELINE_WINDOW_S",
    "EpisodeInput",
    "EpisodeResult",
    "EpisodeValidity",
    "OnsetMode",
    "ReplaySample",
    "ReplayedDetection",
    "SoakResult",
    "replay_stream",
    "score_episode",
    "score_soak",
    "validate_episode",
]

BASELINE_WINDOW_S: float = 600.0


class OnsetMode(StrEnum):
    """Derived detector mode at episode onset."""

    MODEL = "model"
    NOT_MODEL = "not_model"
    UNKNOWN = "unknown"


class ReplaySample(BaseModel):
    """Pure input row for replay_stream."""

    model_config = ConfigDict(frozen=True)

    sample: Sample
    anomaly_score: float | None = None
    detection_level: int | None = None


class ReplayedDetection(BaseModel):
    """Result of replaying one stored sample through IncidentTracker and FixedLimits."""

    model_config = ConfigDict(frozen=True)

    timestamp: float
    score: float | None = None
    level: DetectionLevel
    source: DetectionSource
    mode: DetectionMode
    events: tuple[IncidentEvent, ...] = Field(default_factory=tuple)
    incident_open: bool
    llm_running: bool = False


class EpisodeInput(BaseModel):
    """Minimal pure episode descriptor for score_episode."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    fault_type: str
    onset_ts: float
    end_ts: float | None = None


class EpisodeValidity(BaseModel):
    """Validity outcome for a single fault episode under decision 0012."""

    model_config = ConfigDict(frozen=True)

    valid: bool
    mode_at_onset: OnsetMode
    invalid_reason: str | None = None


class EpisodeResult(BaseModel):
    """Scored metrics for a single fault episode."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    fault_type: str
    onset_ts: float
    end_ts: float | None
    valid: bool
    mode_at_onset: OnsetMode
    invalid_reason: str | None
    detected: bool
    time_to_open_s: float | None
    time_to_ready_s: float | None
    ready_source: DetectionSource | None
    cleared: bool
    cleared_ts: float | None
    model_share: float | None


class SoakResult(BaseModel):
    """False-alarm and gap metrics over a soak window starting at soak_start_ts."""

    model_config = ConfigDict(frozen=True)

    soak_start_ts: float
    hours: float
    opens: int
    readys: int
    opens_per_hour: float
    readys_per_hour: float
    readys_by_limit: int
    readys_by_model: int
    gap_count: int
    max_observed_gap_s: float
    has_gaps: bool


def replay_stream(
    rows: Sequence[ReplaySample],
    settings: DetectorSettings,
    limits: FixedLimits,
) -> list[ReplayedDetection]:
    """Replay stored samples through IncidentTracker.from_settings and FixedLimits.

    Rows with sample.llm_running=True bypass the tracker, matching Detector.observe.
    """
    tracker = IncidentTracker.from_settings(settings)
    results: list[ReplayedDetection] = []

    for row in rows:
        mode = DetectionMode.COLD_START if row.anomaly_score is None else DetectionMode.MODEL
        if row.sample.llm_running:
            results.append(
                ReplayedDetection(
                    timestamp=row.sample.timestamp,
                    score=row.anomaly_score,
                    level=DetectionLevel.NORMAL,
                    source=DetectionSource.NONE,
                    mode=mode,
                    events=(),
                    incident_open=tracker.incident_open,
                    llm_running=True,
                )
            )
            continue

        if row.detection_level is None:
            raise ValueError(f"Unscored non-llm_running sample at timestamp {row.sample.timestamp}")
        level = DetectionLevel(row.detection_level)
        limit_level = limits.level(row.sample)

        if level == DetectionLevel.NORMAL:
            source = DetectionSource.NONE
        elif limit_level >= level:
            source = DetectionSource.LIMIT
        else:
            source = DetectionSource.MODEL

        events = tracker.update(level, row.sample.timestamp)
        results.append(
            ReplayedDetection(
                timestamp=row.sample.timestamp,
                score=row.anomaly_score,
                level=level,
                source=source,
                mode=mode,
                events=events,
                incident_open=tracker.incident_open,
                llm_running=False,
            )
        )

    return results


def validate_episode(
    detections: Sequence[ReplayedDetection],
    onset_ts: float,
    max_gap_s: float,
) -> EpisodeValidity:
    """Validate an episode against 0012: model mode at onset and clean 10-min baseline."""
    onset_candidates = [d for d in detections if onset_ts - max_gap_s <= d.timestamp <= onset_ts]
    if not onset_candidates:
        return EpisodeValidity(
            valid=False,
            mode_at_onset=OnsetMode.UNKNOWN,
            invalid_reason="no_sample_before_onset",
        )

    at_onset = onset_candidates[-1]
    if at_onset.llm_running or at_onset.score is None:
        return EpisodeValidity(
            valid=False,
            mode_at_onset=OnsetMode.NOT_MODEL,
            invalid_reason="not_model_mode_at_onset",
        )

    window_start = onset_ts - BASELINE_WINDOW_S
    baseline = [d for d in detections if window_start <= d.timestamp < onset_ts]
    if not baseline:
        return EpisodeValidity(
            valid=False,
            mode_at_onset=OnsetMode.MODEL,
            invalid_reason="empty_baseline",
        )

    before_window = [d for d in detections if d.timestamp < window_start]
    leading_anchor = before_window[-1].timestamp if before_window else window_start
    if baseline[0].timestamp - leading_anchor > max_gap_s:
        return EpisodeValidity(
            valid=False,
            mode_at_onset=OnsetMode.MODEL,
            invalid_reason="gap_in_baseline",
        )

    for prev, curr in zip(baseline, baseline[1:], strict=False):
        if curr.timestamp - prev.timestamp > max_gap_s:
            return EpisodeValidity(
                valid=False,
                mode_at_onset=OnsetMode.MODEL,
                invalid_reason="gap_in_baseline",
            )

    if baseline[-1].incident_open:
        return EpisodeValidity(
            valid=False,
            mode_at_onset=OnsetMode.MODEL,
            invalid_reason="dirty_baseline",
        )

    for d in baseline:
        if any(ev.type == EventType.READY_FOR_PLANNING for ev in d.events):
            return EpisodeValidity(
                valid=False,
                mode_at_onset=OnsetMode.MODEL,
                invalid_reason="dirty_baseline",
            )

    return EpisodeValidity(
        valid=True,
        mode_at_onset=OnsetMode.MODEL,
        invalid_reason=None,
    )


def score_episode(
    detections: Sequence[ReplayedDetection],
    episode: EpisodeInput,
    max_gap_s: float,
    next_onset_ts: float | None = None,
) -> EpisodeResult:
    """Score a single fault episode over [onset_ts, end_ts) with bounded cleared search."""
    validity = validate_episode(detections, onset_ts=episode.onset_ts, max_gap_s=max_gap_s)
    window_end = episode.end_ts if episode.end_ts is not None else math.inf
    window_dets = [d for d in detections if episode.onset_ts <= d.timestamp < window_end]

    time_to_open: float | None = None
    if window_dets:
        if window_dets[0].incident_open:
            time_to_open = 0.0
        else:
            for d in window_dets[1:]:
                if d.incident_open:
                    time_to_open = d.timestamp - episode.onset_ts
                    break

    first_ready_ts: float | None = None
    ready_source: DetectionSource | None = None
    for d in window_dets:
        for ev in d.events:
            if ev.type == EventType.READY_FOR_PLANNING:
                first_ready_ts = ev.timestamp
                ready_source = d.source
                break
        if first_ready_ts is not None:
            break

    detected = first_ready_ts is not None
    time_to_ready = (first_ready_ts - episode.onset_ts) if first_ready_ts is not None else None

    clear_end = next_onset_ts if next_onset_ts is not None else math.inf
    cleared = False
    cleared_ts: float | None = None
    for d in detections:
        if not (episode.onset_ts <= d.timestamp < clear_end):
            continue
        for ev in d.events:
            if ev.type == EventType.CLEARED:
                cleared = True
                cleared_ts = ev.timestamp
                break
        if cleared:
            break

    non_normal = [d for d in window_dets if d.level > DetectionLevel.NORMAL]
    if non_normal:
        model_cnt = sum(1 for d in non_normal if d.source == DetectionSource.MODEL)
        model_share: float | None = model_cnt / len(non_normal)
    else:
        model_share = None

    return EpisodeResult(
        run_id=episode.run_id,
        fault_type=episode.fault_type,
        onset_ts=episode.onset_ts,
        end_ts=episode.end_ts,
        valid=validity.valid,
        mode_at_onset=validity.mode_at_onset,
        invalid_reason=validity.invalid_reason,
        detected=detected,
        time_to_open_s=time_to_open,
        time_to_ready_s=time_to_ready,
        ready_source=ready_source,
        cleared=cleared,
        cleared_ts=cleared_ts,
        model_share=model_share,
    )


def score_soak(
    detections: Sequence[ReplayedDetection],
    soak_start_ts: float,
    max_gap_s: float,
) -> SoakResult:
    """Score false alarms and gaps strictly at or after soak_start_ts."""
    soak_dets = [d for d in detections if d.timestamp >= soak_start_ts]
    if not soak_dets:
        return SoakResult(
            soak_start_ts=soak_start_ts,
            hours=0.0,
            opens=0,
            readys=0,
            opens_per_hour=0.0,
            readys_per_hour=0.0,
            readys_by_limit=0,
            readys_by_model=0,
            gap_count=0,
            max_observed_gap_s=0.0,
            has_gaps=False,
        )

    hours = max(0.0, (soak_dets[-1].timestamp - soak_start_ts) / 3600.0)
    opens = 0
    readys = 0
    readys_by_limit = 0
    readys_by_model = 0

    for d in soak_dets:
        for ev in d.events:
            if ev.type == EventType.OPENED:
                opens += 1
            elif ev.type == EventType.READY_FOR_PLANNING:
                readys += 1
                if d.source == DetectionSource.LIMIT:
                    readys_by_limit += 1
                elif d.source == DetectionSource.MODEL:
                    readys_by_model += 1

    gap_count = 0
    max_gap = 0.0
    for prev, curr in zip(soak_dets, soak_dets[1:], strict=False):
        gap = curr.timestamp - prev.timestamp
        if gap > max_gap:
            max_gap = gap
        if gap > max_gap_s:
            gap_count += 1

    return SoakResult(
        soak_start_ts=soak_start_ts,
        hours=hours,
        opens=opens,
        readys=readys,
        opens_per_hour=(opens / hours) if hours > 0.0 else 0.0,
        readys_per_hour=(readys / hours) if hours > 0.0 else 0.0,
        readys_by_limit=readys_by_limit,
        readys_by_model=readys_by_model,
        gap_count=gap_count,
        max_observed_gap_s=max_gap,
        has_gaps=gap_count > 0,
    )
