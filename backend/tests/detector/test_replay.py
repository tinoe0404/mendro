"""Tests for pure replay, episode validation/scoring, soak scoring, and live parity."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from mendro.collector.fakes import make_sample
from mendro.config.settings import DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.fakes import FakeScorer
from mendro.detector.limits import FixedLimits
from mendro.detector.replay import (
    EpisodeInput,
    OnsetMode,
    ReplaySample,
    replay_stream,
    score_episode,
    score_soak,
    validate_episode,
)
from mendro.detector.step import DetectionStep
from mendro.detector.thresholds import Thresholds
from mendro.detector.types import DetectionSource, EventType
from mendro.storage.sample_repository import SqliteSampleRepository


def _settings(**overrides: Any) -> DetectorSettings:
    defaults: dict[str, Any] = {
        "persistence_m": 2,
        "persistence_n": 3,
        "clear_samples": 2,
        "max_gap_s": 15.0,
    }
    defaults.update(overrides)
    return DetectorSettings(**defaults)


def _limits() -> FixedLimits:
    return FixedLimits(
        cpu_pct=90.0,
        ram_pct=90.0,
        disk_pct=90.0,
        disk_growth_pct_per_min=1.0,
    )


def _row(
    ts: float,
    *,
    score: float | None = 0.2,
    level: int = 0,
    cpu_pct: float = 10.0,
    llm_running: bool = False,
) -> ReplaySample:
    return ReplaySample(
        sample=make_sample(timestamp=ts, cpu_pct=cpu_pct, llm_running=llm_running),
        anomaly_score=score,
        detection_level=level,
    )


def _clean_baseline_rows(
    onset_ts: float,
    *,
    step_s: float = 5.0,
    last_score: float | None = 0.2,
    last_llm: bool = False,
) -> list[ReplaySample]:
    rows: list[ReplaySample] = []
    ts = onset_ts - 600.0
    while ts < onset_ts:
        is_last = ts + step_s >= onset_ts
        rows.append(
            _row(
                ts,
                score=last_score if is_last else 0.2,
                level=0,
                llm_running=last_llm if is_last else False,
            )
        )
        ts += step_s
    return rows


class TestValidEpisodeRule:
    def test_valid_when_clean_baseline_and_model_mode_at_onset(self) -> None:
        onset = 2000.0
        rows = _clean_baseline_rows(onset)
        replayed = replay_stream(rows, _settings(), _limits())
        validity = validate_episode(replayed, onset_ts=onset, max_gap_s=15.0)
        assert validity.valid is True
        assert validity.mode_at_onset == OnsetMode.MODEL
        assert validity.invalid_reason is None

    def test_invalid_when_cold_start_at_onset(self) -> None:
        onset = 2000.0
        rows = _clean_baseline_rows(onset, last_score=None)
        replayed = replay_stream(rows, _settings(), _limits())
        validity = validate_episode(replayed, onset_ts=onset, max_gap_s=15.0)
        assert validity.valid is False
        assert validity.mode_at_onset == OnsetMode.NOT_MODEL

    def test_invalid_when_llm_running_at_onset(self) -> None:
        onset = 2000.0
        rows = _clean_baseline_rows(onset, last_score=0.2, last_llm=True)
        replayed = replay_stream(rows, _settings(), _limits())
        validity = validate_episode(replayed, onset_ts=onset, max_gap_s=15.0)
        assert validity.valid is False
        assert validity.mode_at_onset == OnsetMode.NOT_MODEL

    def test_invalid_when_no_sample_within_gap_before_onset(self) -> None:
        onset = 2000.0
        rows = [_row(1980.0)]  # 20s > max_gap_s=15s
        replayed = replay_stream(rows, _settings(), _limits())
        validity = validate_episode(replayed, onset_ts=onset, max_gap_s=15.0)
        assert validity.valid is False
        assert validity.mode_at_onset == OnsetMode.UNKNOWN

    def test_invalid_when_gap_in_10_min_baseline(self) -> None:
        onset = 2000.0
        rows = [
            r for r in _clean_baseline_rows(onset) if not (1700.0 < r.sample.timestamp < 1730.0)
        ]
        replayed = replay_stream(rows, _settings(), _limits())
        validity = validate_episode(replayed, onset_ts=onset, max_gap_s=15.0)
        assert validity.valid is False

    def test_invalid_when_dirty_baseline_ready_or_open_at_onset(self) -> None:
        onset = 2000.0
        # 1) READY_FOR_PLANNING inside 10 min baseline -> invalid
        rows_ready = _clean_baseline_rows(onset)
        for ts in (1800.0, 1805.0, 1810.0):
            idx = next(i for i, r in enumerate(rows_ready) if r.sample.timestamp == ts)
            rows_ready[idx] = _row(ts, score=0.9, level=2)
        replayed_ready = replay_stream(rows_ready, _settings(), _limits())
        v_ready = validate_episode(replayed_ready, onset_ts=onset, max_gap_s=15.0)
        assert v_ready.valid is False
        assert v_ready.invalid_reason == "dirty_baseline"

        # 2) Incident still open at onset -> invalid
        rows_open = _clean_baseline_rows(onset)
        idx_last = next(i for i, r in enumerate(rows_open) if r.sample.timestamp == 1995.0)
        rows_open[idx_last] = _row(1995.0, score=0.9, level=1)
        replayed_open = replay_stream(rows_open, _settings(), _limits())
        v_open = validate_episode(replayed_open, onset_ts=onset, max_gap_s=15.0)
        assert v_open.valid is False
        assert v_open.invalid_reason == "dirty_baseline"

    def test_valid_when_transient_open_cleared_before_onset(self) -> None:
        onset = 2000.0
        rows = _clean_baseline_rows(onset)
        # Single transient OPENED (level=1) that clears before onset (no READY)
        idx = next(i for i, r in enumerate(rows) if r.sample.timestamp == 1800.0)
        rows[idx] = _row(1800.0, score=0.5, level=1)
        replayed = replay_stream(rows, _settings(), _limits())
        validity = validate_episode(replayed, onset_ts=onset, max_gap_s=15.0)
        assert validity.valid is True


class TestEpisodeAndSoakScoring:
    def test_episode_detection_model_vs_limit_and_cleared_bounded_by_next_onset(self) -> None:
        onset = 2000.0
        end = 2030.0
        next_onset = 2050.0
        rows = _clean_baseline_rows(onset)
        # Episode: 2000 (model UPPER), 2005 (limit UPPER -> READY),
        # 2035 (NORMAL), 2040 (NORMAL -> CLEARED)
        rows.extend(
            [
                _row(2000.0, score=0.95, level=2, cpu_pct=20.0),
                _row(2005.0, score=0.95, level=2, cpu_pct=95.0),
                _row(2035.0, score=0.1, level=0, cpu_pct=10.0),
                _row(2040.0, score=0.1, level=0, cpu_pct=10.0),
            ]
        )
        replayed = replay_stream(rows, _settings(), _limits())
        ep = EpisodeInput(
            run_id="ep1",
            fault_type="disk_temp_files",
            onset_ts=onset,
            end_ts=end,
        )
        res = score_episode(replayed, ep, max_gap_s=15.0, next_onset_ts=next_onset)
        assert res.valid is True
        assert res.detected is True
        assert res.time_to_open_s == pytest.approx(0.0)
        assert res.time_to_ready_s == pytest.approx(5.0)
        assert res.ready_source == DetectionSource.LIMIT
        assert res.cleared is True
        assert res.cleared_ts == pytest.approx(2040.0)
        assert res.model_share == pytest.approx(0.5)

        # If next_onset is 2038.0 (before CLEARED at 2040.0), cleared must be False
        res_bounded = score_episode(replayed, ep, max_gap_s=15.0, next_onset_ts=2038.0)
        assert res_bounded.cleared is False
        assert res_bounded.cleared_ts is None

    def test_soak_counts_only_events_at_or_after_soak_start_ts(self) -> None:
        rows = [
            # Before soak_start_ts=1000.0: should NOT be counted
            _row(980.0, score=0.95, level=2),
            _row(985.0, score=0.95, level=2),
            _row(990.0, score=0.1, level=0),
            _row(995.0, score=0.1, level=0),
            # At/after soak_start_ts=1000.0: 1 OPENED + 1 READY (MODEL), 1 hour window
            _row(1000.0, score=0.1, level=0),
            _row(1005.0, score=0.95, level=2),
            _row(1010.0, score=0.95, level=2),
            _row(4600.0, score=0.1, level=0),
        ]
        replayed = replay_stream(rows, _settings(), _limits())
        soak = score_soak(replayed, soak_start_ts=1000.0, max_gap_s=15.0)
        assert soak.hours == pytest.approx(1.0)
        assert soak.opens == 1
        assert soak.readys == 1
        assert soak.readys_by_model == 1
        assert soak.readys_by_limit == 0
        assert soak.opens_per_hour == pytest.approx(1.0)
        assert soak.readys_per_hour == pytest.approx(1.0)
        assert soak.has_gaps is True

    def test_llm_running_rows_are_skipped_by_replay(self) -> None:
        # With clear_samples=2, an llm_running row in the middle must NOT clear the incident
        rows = [
            _row(100.0, score=0.95, level=2),
            _row(105.0, score=0.1, level=0),
            _row(110.0, score=0.1, level=0, llm_running=True),
            _row(115.0, score=0.1, level=0),
        ]
        replayed = replay_stream(rows, _settings(), _limits())
        assert replayed[2].events == ()
        assert replayed[2].incident_open is True
        assert [e.type for e in replayed[3].events] == [EventType.CLEARED]


class TestReplayMatchesLive:
    def test_replay_equals_live_detection_step_including_gap_and_llm(
        self, caplog: pytest.LogCaptureFixture, tmp_path: Path
    ) -> None:
        settings = _settings()
        limits = _limits()
        scores_by_ts = {
            100.0: 0.2,
            105.0: 0.9,  # OPENED
            110.0: 0.9,  # READY_FOR_PLANNING
            115.0: 0.1,  # llm_running -> bypassed
            120.0: 0.1,  # clear 1
            125.0: 0.1,  # clear 2 -> CLEARED
            # Gap > 15s (125 -> 160)
            160.0: 0.9,  # OPENED
            165.0: 0.1,  # clear 1
            170.0: 0.9,  # resets clear_count
            175.0: 0.9,  # READY_FOR_PLANNING
        }
        scorer = FakeScorer(
            thresholds=Thresholds(lower=0.5, upper=0.8),
            trained_at=0.0,
            script=lambda s: scores_by_ts[s.timestamp],
        )
        repo = SqliteSampleRepository(tmp_path / "live.db")
        detector = Detector.from_settings(settings=settings, limits=limits, scorer=scorer)
        step = DetectionStep(detector=detector, sink=repo)

        stream = [
            make_sample(timestamp=100.0),
            make_sample(timestamp=105.0),
            make_sample(timestamp=110.0),
            make_sample(timestamp=115.0, llm_running=True),
            make_sample(timestamp=120.0),
            make_sample(timestamp=125.0),
            make_sample(timestamp=160.0),
            make_sample(timestamp=165.0),
            make_sample(timestamp=170.0),
            make_sample(timestamp=175.0),
        ]

        caplog.set_level(logging.INFO, logger="mendro.detector.step")
        for sample in stream:
            repo.add(sample)
            step.export(sample)

        live_events = [
            rec.getMessage() for rec in caplog.records if rec.name == "mendro.detector.step"
        ]

        stored = repo.range_scored(0.0, 1000.0)
        replay_inputs = [
            ReplaySample(
                sample=r.sample,
                anomaly_score=r.anomaly_score,
                detection_level=r.detection_level,
            )
            for r in stored
        ]
        replayed = replay_stream(replay_inputs, settings=settings, limits=limits)
        replayed_events = [
            f"incident {ev.seq} {ev.type.name} at {det.timestamp}"
            for det in replayed
            for ev in det.events
        ]

        assert replayed_events == live_events
        repo.close()
