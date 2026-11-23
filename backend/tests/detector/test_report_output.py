"""Tests for report text formatting and long-format CSV output."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.report import (
    CriterionResult,
    ReportConfig,
    run_report,
)
from mendro.detector.report_output import (
    build_csv_rows,
    format_text,
    write_csv,
)
from mendro.models import FaultType

_TEST_LIMITS = FixedLimits(
    cpu_pct=90.0,
    ram_pct=90.0,
    disk_pct=90.0,
    disk_growth_pct_per_min=50.0,
)


@pytest.fixture(scope="module")
def sample_report() -> object:
    cfg = ReportConfig(
        seeds=2,
        train_samples=150,
        normal_samples=1000,
        fault_samples=400,
        fault_onset_index=100,
        fault_duration_samples=100,
        base_seed=42,
        detector_settings=DetectorSettings(min_train_samples=100, n_estimators=15),
    )
    return run_report(cfg, _TEST_LIMITS)


class TestFormatText:
    def test_format_text_contains_required_sections_and_values(self, sample_report: object) -> None:
        text_no_crit = format_text(sample_report, [])  # type: ignore[arg-type]

        # 1. Header sentence
        assert (
            "SYNTHETIC DATA. Not final. service_down and config_error signatures "
            "are placeholders until V1." in text_no_crit
        )

        # 2. Key parameters
        assert "Seeds: 2" in text_no_crit
        assert "Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 50.0%/min" in text_no_crit
        assert "Mean thresholds:" in text_no_crit
        assert "Versions:" in text_no_crit

        # 3. Every fault type appears
        for ft in (
            FaultType.DISK_TEMP_FILES,
            FaultType.DISK_LOGS,
            FaultType.MEMORY_LEAK,
            FaultType.SERVICE_DOWN,
            FaultType.CONFIG_ERROR,
        ):
            assert ft.value in text_no_crit

        # 4. Both mode names
        assert "model_plus_limits" in text_no_crit
        assert "limits_only" in text_no_crit

        # 5. Tables
        assert "1. Detections per Fault and Mode" in text_no_crit
        assert "2. Anomaly Score Saturation per Fault (Model Mode)" in text_no_crit
        assert "3. False Alarms and Rate Statistics per Mode" in text_no_crit

        # 6. Default no-criteria sentence
        assert "No pass criteria set (decision D11)." in text_no_crit

    def test_format_text_criteria_pass_fail(self, sample_report: object) -> None:
        criteria_results = [
            CriterionResult(name="min_detection_rate", passed=True, observed=0.8, limit=0.5),
            CriterionResult(name="max_false_ready_per_hour", passed=False, observed=1.2, limit=0.5),
        ]
        text = format_text(sample_report, criteria_results)  # type: ignore[arg-type]

        assert "4. Acceptance Criteria Evaluation" in text
        assert "PASS" in text
        assert "FAIL" in text
        assert "min_detection_rate: PASS" in text
        assert "max_false_ready_per_hour: FAIL" in text

    def test_format_text_custom_non_policy_limits(self) -> None:
        custom_limits = FixedLimits(
            cpu_pct=77.0,
            ram_pct=66.0,
            disk_pct=55.0,
            disk_growth_pct_per_min=3.5,
        )
        cfg = ReportConfig(
            seeds=1,
            train_samples=100,
            normal_samples=1000,
            fault_samples=400,
            fault_onset_index=100,
            fault_duration_samples=100,
            base_seed=42,
            detector_settings=DetectorSettings(min_train_samples=100, n_estimators=10),
        )
        report = run_report(cfg, custom_limits)
        text = format_text(report, [])
        assert "Fixed limits: cpu 77.0%, ram 66.0%, disk 55.0%, growth 3.5%/min" in text

    def test_format_text_real_policy_limits(self) -> None:
        from mendro.config.loader import load_policy

        policy = load_policy()
        real_limits = FixedLimits.from_thresholds(policy.thresholds)
        cfg = ReportConfig(
            seeds=1,
            train_samples=100,
            normal_samples=1000,
            fault_samples=400,
            fault_onset_index=100,
            fault_duration_samples=100,
            base_seed=42,
            detector_settings=DetectorSettings(min_train_samples=100, n_estimators=10),
        )
        report = run_report(cfg, real_limits)
        text = format_text(report, [])
        assert "Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 2.0%/min" in text


class TestWriteCsv:
    def test_build_csv_rows_structure(self, sample_report: object) -> None:
        rows = build_csv_rows(sample_report)  # type: ignore[arg-type]
        assert len(rows) > 0

        # Check column count
        for r in rows:
            assert len(r) == 6
            section, mode, subject, seed, metric, val = r
            assert section in ("fault", "normal", "saturation", "summary", "replay")
            assert isinstance(seed, str)
            assert isinstance(metric, str)

    def test_write_csv_creates_parent_dir_and_overwrites(
        self, tmp_path: Path, sample_report: object
    ) -> None:
        out_csv = tmp_path / "nested" / "dir" / "report.csv"
        write_csv(out_csv, sample_report)  # type: ignore[arg-type]

        assert out_csv.exists()

        # Read back with csv.reader
        with open(out_csv, newline="", encoding="utf-8") as f:
            reader = list(csv.reader(f))

        header = reader[0]
        assert header == ["section", "mode", "subject", "seed", "metric", "value"]

        expected_rows = build_csv_rows(sample_report)  # type: ignore[arg-type]
        assert len(reader) == len(expected_rows) + 1  # header + data rows

        # Overwrite works
        write_csv(out_csv, sample_report)  # type: ignore[arg-type]
        assert out_csv.exists()
