"""Tests for detector CLI and argument parsing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mendro.detector.__main__ import build_parser, main
from mendro.detector.ports import ModelError
from mendro.detector.report import CriterionResult
from mendro.models import FaultType


class TestCliParser:
    def test_build_parser_defaults(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.seeds == 5
        assert args.train_samples == 17_280
        assert args.normal_samples == 120_960
        assert args.fault_samples == 3_000
        assert args.fault_onset_index == 1_000
        assert args.fault_duration_samples == 1_000
        assert args.base_seed == 1234
        assert args.out_dir == Path("evaluation/out/detector")
        assert args.no_figures is False
        assert args.min_detection_rate is None
        assert args.required_faults is None

    def test_argument_validation(self) -> None:
        parser = build_parser()

        # Negative seeds
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--seeds", "-1"])
        assert exc_info.value.code == 2

        # Rate out of range (> 1.0)
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--min-detection-rate", "1.5"])
        assert exc_info.value.code == 2

        # Rate out of range (< 0.0)
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--min-detection-rate", "-0.1"])
        assert exc_info.value.code == 2

        # Unknown fault type
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--required-faults", "disk_temp_files,bogus_fault"])
        assert exc_info.value.code == 2

        # Valid required faults
        parsed = parser.parse_args(["--required-faults", "disk_temp_files,memory_leak"])
        assert parsed.required_faults == [
            FaultType.DISK_TEMP_FILES,
            FaultType.MEMORY_LEAK,
        ]


class TestCliExecution:
    def test_main_argparse_error_returns_2(self) -> None:
        code = main(["--seeds", "not-a-number"])
        assert code == 2

    @patch("mendro.detector.__main__.run_report")
    @patch("mendro.detector.__main__.format_text")
    def test_main_success_no_criteria(
        self,
        mock_format: MagicMock,
        mock_run: MagicMock,
        tmp_path: Path,
    ) -> None:
        mock_report = MagicMock()
        mock_report.seed_runs = []
        mock_report.figure_artifacts = []
        mock_run.return_value = mock_report
        mock_format.return_value = "REPORT_TEXT"

        code = main(["--out-dir", str(tmp_path), "--no-figures"])
        assert code == 0
        assert (tmp_path / "report.csv").exists()

    @patch("mendro.detector.__main__.run_report")
    @patch("mendro.detector.__main__.format_text")
    @patch("mendro.detector.__main__.evaluate_criteria")
    def test_main_criteria_pass_and_fail(
        self,
        mock_eval: MagicMock,
        mock_format: MagicMock,
        mock_run: MagicMock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        mock_report = MagicMock()
        mock_report.seed_runs = []
        mock_report.figure_artifacts = []
        mock_report.summary = MagicMock()
        mock_run.return_value = mock_report
        mock_format.return_value = "REPORT_TEXT"

        # 1. Passing criteria
        mock_eval.return_value = [
            CriterionResult(name="min_detection_rate", passed=True, observed=0.9, limit=0.5)
        ]
        code_pass = main(
            ["--out-dir", str(tmp_path), "--no-figures", "--min-detection-rate", "0.5"]
        )
        assert code_pass == 0

        # 2. Failing criteria
        mock_eval.return_value = [
            CriterionResult(name="min_detection_rate", passed=False, observed=0.3, limit=0.5)
        ]
        code_fail = main(
            ["--out-dir", str(tmp_path), "--no-figures", "--min-detection-rate", "0.5"]
        )
        assert code_fail == 1
        captured = capsys.readouterr()
        assert "Acceptance criteria FAILED: min_detection_rate" in captured.err

    @patch("mendro.detector.__main__.run_report")
    def test_main_model_error_returns_1(
        self,
        mock_run: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        mock_run.side_effect = ModelError("Fitting failed")
        code = main(["--no-figures"])
        assert code == 1
        captured = capsys.readouterr()
        assert "Error during model fitting/scoring: Fitting failed" in captured.err

    @patch("mendro.detector.__main__.run_report")
    def test_main_keyboard_interrupt_returns_130(
        self,
        mock_run: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        mock_run.side_effect = KeyboardInterrupt()
        code = main(["--no-figures"])
        assert code == 130
        captured = capsys.readouterr()
        assert "Interrupted by user." in captured.err


class TestCliEndToEnd:
    def test_end_to_end_bounded_run(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        out_dir = tmp_path / "out"
        code = main(
            [
                "--seeds",
                "2",
                "--train-samples",
                "120",
                "--normal-samples",
                "1000",
                "--fault-samples",
                "200",
                "--fault-onset-index",
                "50",
                "--fault-duration-samples",
                "50",
                "--out-dir",
                str(out_dir),
            ]
        )
        assert code == 0

        # 1. Output CSV and figures exist
        assert (out_dir / "report.csv").exists()
        for ft in (
            FaultType.DISK_TEMP_FILES,
            FaultType.DISK_LOGS,
            FaultType.MEMORY_LEAK,
            FaultType.SERVICE_DOWN,
            FaultType.CONFIG_ERROR,
        ):
            assert (out_dir / f"detector_{ft.value}.png").exists()

        # 2. Output stdout text contains report tables
        captured = capsys.readouterr()
        assert "MENDRO DETECTION EVALUATION REPORT" in captured.out
        assert "1. Detections per Fault and Mode" in captured.out
        assert "Wrote CSV report:" in captured.out
