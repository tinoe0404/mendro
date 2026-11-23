"""Tests for retrain-aware replay in detection evaluation report."""

from __future__ import annotations

import pytest

from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.report import (
    CriterionResult,
    ModeSummary,
    Report,
    ReportConfig,
    ReportCriteria,
    Summary,
    evaluate_criteria,
)
from mendro.detector.report_output import build_csv_rows, format_text
from mendro.detector.report_replay import (
    ReplaySeedResult,
    ReplaySummary,
    run_replay,
)

_TEST_LIMITS = FixedLimits(
    cpu_pct=90.0,
    ram_pct=90.0,
    disk_pct=90.0,
    disk_growth_pct_per_min=2.0,
)


def _make_dummy_summary(
    max_opens: float = 1.0,
    max_readys: float = 0.5,
) -> Summary:
    from mendro.detector.report import FIVE_FAULTS, REPORT_MODES, FaultSummary

    f_sum = FaultSummary(
        detection_rate=1.0,
        raw_ready_rate=1.0,
        ready_source_counts={"model": 1, "limit": 0, "none": 0},
        time_to_open_min=10.0,
        time_to_open_median=10.0,
        time_to_open_max=10.0,
        time_to_ready_min=20.0,
        time_to_ready_median=20.0,
        time_to_ready_max=20.0,
        fault_median_score=0.5,
        fault_p95_score=0.8,
        fault_above_lower=0.5,
        fault_above_upper=0.2,
        control_median_score=0.1,
        control_p95_score=0.2,
        control_above_lower=0.01,
        control_above_upper=0.001,
    )
    mode_s = ModeSummary(
        mean_opens_per_hour=max_opens / 2,
        max_opens_per_hour=max_opens,
        mean_readys_per_hour=max_readys / 2,
        max_readys_per_hour=max_readys,
        mean_in_sample_above_lower=0.01,
        mean_in_sample_above_upper=0.001,
        mean_held_out_above_lower=0.01,
        mean_held_out_above_upper=0.001,
        mean_model_share=None,
        mean_lower_threshold=0.1,
        mean_upper_threshold=0.5,
        total_readys_by_limit=0,
        total_readys_by_model=0,
    )
    return Summary(
        faults={ft: dict.fromkeys(REPORT_MODES, f_sum) for ft in FIVE_FAULTS},
        modes={"model_plus_limits": mode_s, "limits_only": mode_s},
    )


class TestReportReplay:
    """Tests for run_replay computation engine."""

    def test_run_replay_zero_seeds_returns_empty_summary(self) -> None:
        cfg = ReportConfig(
            replay_seeds=0,
            train_samples=200,
            normal_samples=1000,
            detector_settings=DetectorSettings(min_train_samples=100),
        )
        summary = run_replay(cfg, _TEST_LIMITS)
        assert len(summary.seeds) == 0
        assert summary.worst_opens_per_hour == 0.0
        assert summary.worst_readys_per_hour == 0.0

    def test_run_replay_executes_and_returns_valid_metrics(self) -> None:
        # Fast configuration: 1200 samples (at 5s = 6000s = 1.67h),
        # retrain every 1000s (200 samples)
        det_s = DetectorSettings(
            min_train_samples=100,
            train_window_s=5000.0,
            retrain_interval_s=1000.0,
            exclusion_margin_s=60.0,
            n_estimators=10,
        )
        cfg = ReportConfig(
            replay_seeds=1,
            normal_samples=1200,
            train_samples=200,
            interval_s=5.0,
            detector_settings=det_s,
        )
        summary = run_replay(cfg, _TEST_LIMITS)
        assert len(summary.seeds) == 1
        s0 = summary.seeds[0]
        assert s0.seed_index == 0
        assert s0.total_samples == 1200
        assert s0.hours == pytest.approx(1200 * 5.0 / 3600.0)
        assert s0.retrains_attempted >= 1
        assert s0.retrains_succeeded >= 1
        assert s0.retrains_starved == 0
        assert s0.final_lower_threshold is not None
        assert s0.final_upper_threshold is not None
        assert s0.final_lower_threshold < s0.final_upper_threshold
        assert summary.worst_opens_per_hour == s0.opens_per_hour
        assert summary.worst_readys_per_hour == s0.readys_per_hour
        assert summary.total_succeeded == s0.retrains_succeeded
        assert summary.total_starved == 0


class TestCriteriaWithReplay:
    """Tests evaluating criteria against replay vs static metrics."""

    def test_criteria_evaluates_against_replay_when_provided(self) -> None:
        static_summary = _make_dummy_summary(max_opens=2.0, max_readys=1.0)
        # Replay has different numbers: opens=0.4, readys=0.08
        replay_s0 = ReplaySeedResult(
            seed_index=0,
            hours=24.0,
            total_samples=17280,
            retrains_attempted=24,
            retrains_succeeded=24,
            retrains_starved=0,
            opens=10,
            readys=2,
            opens_per_hour=0.417,
            readys_per_hour=0.083,
            flagged_share=0.0,
            final_lower_threshold=0.1,
            final_upper_threshold=0.5,
        )
        replay = ReplaySummary(
            seeds=[replay_s0],
            worst_opens_per_hour=0.417,
            mean_opens_per_hour=0.417,
            worst_readys_per_hour=0.083,
            mean_readys_per_hour=0.083,
            total_starved=0,
            total_succeeded=24,
        )

        criteria = ReportCriteria(
            max_false_ready_per_hour=0.10,
            max_false_open_per_hour=0.50,
        )

        # Static alone fails: static readys=1.0 > 0.10, opens=2.0 > 0.50
        res_static = evaluate_criteria(static_summary, criteria, replay=None)
        assert all(not r.passed for r in res_static)
        assert all(r.source == "static" for r in res_static)

        # With replay, both pass: replay readys=0.083 <= 0.10, opens=0.417 <= 0.50
        res_replay = evaluate_criteria(static_summary, criteria, replay=replay)
        assert all(r.passed for r in res_replay)
        assert all(r.source == "replay" for r in res_replay)
        ready_res = next(r for r in res_replay if r.name == "max_false_ready_per_hour")
        assert ready_res.observed == pytest.approx(0.083)


class TestReportFormattingWithReplay:
    """Tests for format_text and build_csv_rows with replay section."""

    def test_format_text_includes_section_5_and_source_tags(self) -> None:
        cfg = ReportConfig(
            replay_seeds=2,
            train_samples=200,
            normal_samples=1000,
            detector_settings=DetectorSettings(min_train_samples=100),
        )
        replay_s0 = ReplaySeedResult(
            seed_index=0,
            hours=24.0,
            total_samples=17280,
            retrains_attempted=24,
            retrains_succeeded=24,
            retrains_starved=0,
            opens=5,
            readys=1,
            opens_per_hour=0.208,
            readys_per_hour=0.042,
            flagged_share=0.001,
            final_lower_threshold=0.12,
            final_upper_threshold=0.55,
        )
        replay = ReplaySummary(
            seeds=[replay_s0],
            worst_opens_per_hour=0.208,
            mean_opens_per_hour=0.208,
            worst_readys_per_hour=0.042,
            mean_readys_per_hour=0.042,
            total_starved=0,
            total_succeeded=24,
        )
        report = Report(
            config=cfg,
            limits=_TEST_LIMITS,
            seed_runs=[],
            thresholds=[],
            summary=_make_dummy_summary(),
            replay=replay,
        )
        crit_results = [
            CriterionResult(
                name="max_false_ready_per_hour",
                passed=True,
                observed=0.042,
                limit=0.10,
                source="replay",
            )
        ]
        text = format_text(report, crit_results)
        assert "5. Retrain-aware Replay" in text
        assert "0.208" in text
        assert "evaluated against replay" in text

    def test_build_csv_rows_includes_replay_section(self) -> None:
        cfg = ReportConfig(
            replay_seeds=1,
            train_samples=200,
            normal_samples=1000,
            detector_settings=DetectorSettings(min_train_samples=100),
        )
        replay_s0 = ReplaySeedResult(
            seed_index=0,
            hours=24.0,
            total_samples=17280,
            retrains_attempted=24,
            retrains_succeeded=24,
            retrains_starved=0,
            opens=5,
            readys=1,
            opens_per_hour=0.208,
            readys_per_hour=0.042,
            flagged_share=0.001,
            final_lower_threshold=0.12,
            final_upper_threshold=0.55,
        )
        replay = ReplaySummary(
            seeds=[replay_s0],
            worst_opens_per_hour=0.208,
            mean_opens_per_hour=0.208,
            worst_readys_per_hour=0.042,
            mean_readys_per_hour=0.042,
            total_starved=0,
            total_succeeded=24,
        )
        report = Report(
            config=cfg,
            limits=_TEST_LIMITS,
            seed_runs=[],
            thresholds=[],
            summary=_make_dummy_summary(),
            replay=replay,
        )
        rows = build_csv_rows(report)
        replay_rows = [r for r in rows if r[0] == "replay"]
        assert len(replay_rows) >= 5
        metrics = {r[4] for r in replay_rows}
        assert "opens_per_hour" in metrics
        assert "readys_per_hour" in metrics
        assert "worst_readys_per_hour" in metrics
