"""CLI entry point for synthetic anomaly detection evaluation report.

Runs the multi-seed evaluation against normal and injected faulty workloads,
generates diagnostic metrics, exports long-format CSV and publication figures,
and optionally evaluates acceptance criteria gates.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mendro.config.loader import load_policy
from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.ports import ModelError
from mendro.detector.report import (
    FIVE_FAULTS,
    ReportConfig,
    ReportCriteria,
    evaluate_criteria,
    run_report,
)
from mendro.detector.report_figures import write_figures
from mendro.detector.report_output import format_text, write_csv
from mendro.models import FaultType

__all__ = ["build_parser", "main"]


def _parse_required_faults(val: str) -> list[FaultType]:
    """Parse comma-separated fault names into FaultType instances.

    Rejects unknown fault names at parse time.
    """
    if not val.strip():
        return []
    valid_map = {ft.value: ft for ft in FIVE_FAULTS}
    parsed: list[FaultType] = []
    for part in val.split(","):
        clean = part.strip()
        if clean not in valid_map:
            choices = ", ".join(valid_map.keys())
            raise argparse.ArgumentTypeError(
                f"Unknown fault type '{clean}'. Valid choices are: {choices}"
            )
        parsed.append(valid_map[clean])
    return parsed


def _validate_rate(val: str) -> float:
    """Validate float in [0.0, 1.0]."""
    try:
        f = float(val)
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"Invalid float: {val}") from err
    if not (0.0 <= f <= 1.0):
        raise argparse.ArgumentTypeError(f"Rate must be between 0.0 and 1.0, got {f}")
    return f


def _validate_positive_float(val: str) -> float:
    """Validate float > 0.0."""
    try:
        f = float(val)
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"Invalid float: {val}") from err
    if f <= 0.0:
        raise argparse.ArgumentTypeError(f"Value must be positive, got {f}")
    return f


def _validate_non_negative_float(val: str) -> float:
    """Validate float >= 0.0."""
    try:
        f = float(val)
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"Invalid float: {val}") from err
    if f < 0.0:
        raise argparse.ArgumentTypeError(f"Value must be non-negative, got {f}")
    return f


def _validate_positive_int(val: str) -> int:
    """Validate int >= 1."""
    try:
        i = int(val)
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"Invalid integer: {val}") from err
    if i < 1:
        raise argparse.ArgumentTypeError(f"Integer must be >= 1, got {i}")
    return i


def _validate_non_negative_int(val: str) -> int:
    """Validate int >= 0."""
    try:
        i = int(val)
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"Invalid integer: {val}") from err
    if i < 0:
        raise argparse.ArgumentTypeError(f"Integer must be >= 0, got {i}")
    return i


def build_parser() -> argparse.ArgumentParser:
    """Construct argument parser for the detector report CLI."""
    parser = argparse.ArgumentParser(
        prog="python -m mendro.detector",
        description="Run synthetic anomaly detection evaluation report.",
    )

    # Core generation options
    parser.add_argument(
        "--seeds",
        type=_validate_positive_int,
        default=5,
        help="Number of evaluation seeds (default: 5)",
    )
    parser.add_argument(
        "--train-samples",
        type=_validate_positive_int,
        default=17_280,
        help="Number of normal training samples (default: 17280, 24h at 5s)",
    )
    parser.add_argument(
        "--normal-samples",
        type=_validate_positive_int,
        default=120_960,
        help="Number of held-out normal test samples (default: 120960, 7d at 5s)",
    )
    parser.add_argument(
        "--fault-samples",
        type=_validate_positive_int,
        default=3_000,
        help="Total samples per fault episode (default: 3000)",
    )
    parser.add_argument(
        "--fault-onset-index",
        type=_validate_non_negative_int,
        default=1_000,
        help="Sample index of fault injection onset (default: 1000)",
    )
    parser.add_argument(
        "--fault-duration-samples",
        type=_validate_positive_int,
        default=1_000,
        help="Duration of fault in samples (default: 1000)",
    )
    parser.add_argument(
        "--base-seed",
        type=int,
        default=1234,
        help="Base random seed for reproducible sequence spawning (default: 1234)",
    )
    parser.add_argument(
        "--replay-seeds",
        type=_validate_non_negative_int,
        default=2,
        help="Number of seeds to run retrain-aware replay on (default: 2, 0 disables)",
    )

    # Output options
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("evaluation/out/detector"),
        help="Directory to save report.csv and figure plots (default: evaluation/out/detector)",
    )
    parser.add_argument(
        "--no-figures",
        action="store_true",
        help="Skip figure generation (faster for CI and quick runs)",
    )

    # Acceptance criteria flags
    parser.add_argument(
        "--min-detection-rate",
        type=_validate_rate,
        default=None,
        help="Minimum required attributable detection rate across fault episodes [0.0, 1.0]",
    )
    parser.add_argument(
        "--max-time-to-ready-s",
        type=_validate_positive_float,
        default=None,
        help="Maximum allowable mean time to READY in seconds",
    )
    parser.add_argument(
        "--max-time-to-open-s",
        type=_validate_positive_float,
        default=None,
        help="Maximum allowable mean time to OPENED in seconds",
    )
    parser.add_argument(
        "--max-false-ready-per-hour",
        type=_validate_non_negative_float,
        default=None,
        help="Maximum allowable false READY events per hour in held-out normal series",
    )
    parser.add_argument(
        "--max-false-open-per-hour",
        type=_validate_non_negative_float,
        default=None,
        help="Maximum allowable false OPENED events per hour in held-out normal series",
    )
    parser.add_argument(
        "--required-faults",
        type=_parse_required_faults,
        default=None,
        help="Comma-separated fault names that MUST each achieve 100%% detection rate",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Main CLI execution routine.

    Returns:
        Exit code: 0 on success (or criteria pass), 1 on criteria failure or ModelError,
        130 on KeyboardInterrupt, 2 on argparse error.
    """
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        return code

    # Check criteria presence
    has_criteria = any(
        x is not None
        for x in (
            args.min_detection_rate,
            args.max_time_to_ready_s,
            args.max_time_to_open_s,
            args.max_false_ready_per_hour,
            args.max_false_open_per_hour,
            args.required_faults,
        )
    )

    criteria: ReportCriteria | None = None
    if has_criteria:
        criteria = ReportCriteria(
            min_detection_rate=args.min_detection_rate,
            max_time_to_ready_s=args.max_time_to_ready_s,
            max_time_to_open_s=args.max_time_to_open_s,
            max_false_ready_per_hour=args.max_false_ready_per_hour,
            max_false_open_per_hour=args.max_false_open_per_hour,
            required_faults=args.required_faults or [],
        )

    # Ensure min_train_samples does not exceed train_samples for small test/evaluation runs
    base_det_settings = DetectorSettings()
    det_settings = (
        DetectorSettings(min_train_samples=args.train_samples)
        if args.train_samples < base_det_settings.min_train_samples
        else base_det_settings
    )

    config = ReportConfig(
        seeds=args.seeds,
        train_samples=args.train_samples,
        normal_samples=args.normal_samples,
        fault_samples=args.fault_samples,
        fault_onset_index=args.fault_onset_index,
        fault_duration_samples=args.fault_duration_samples,
        base_seed=args.base_seed,
        replay_seeds=args.replay_seeds,
        detector_settings=det_settings,
    )

    # Load policy thresholds dynamically
    try:
        policy = load_policy()
        limits = FixedLimits.from_thresholds(policy.thresholds)
    except (FileNotFoundError, ValueError, KeyError) as err:
        # CLI boundary: handle missing policy or malformed thresholds without Python traceback
        print(f"Error loading policy thresholds: {err}", file=sys.stderr)
        return 1

    print(
        f"Running synthetic detection evaluation ({config.seeds} seeds, "
        f"{config.normal_samples} normal samples, {config.train_samples} train samples)..."
    )

    try:
        report = run_report(config, limits)
    except ModelError as err:
        print(f"Error during model fitting/scoring: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted by user.", file=sys.stderr)
        return 130

    criteria_results = (
        evaluate_criteria(report.summary, criteria, replay=report.replay)
        if criteria is not None
        else []
    )
    text = format_text(report, criteria_results)
    print(text)

    # Write CSV and figures if out_dir is set
    if args.out_dir is not None:
        out_dir = Path(args.out_dir)
        if (
            out_dir == Path("evaluation/out/detector")
            and not Path("evaluation").is_dir()
            and Path("../evaluation").is_dir()
        ):
            out_dir = Path("../evaluation/out/detector")
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_path = out_dir / "report.csv"
        write_csv(csv_path, report)
        print(f"Wrote CSV report: {csv_path}")

        if not args.no_figures:
            fig_paths = write_figures(report.figure_artifacts, out_dir)
            for fp in fig_paths:
                print(f"Wrote figure: {fp}")

    if criteria is not None:
        failed = [cr for cr in criteria_results if not cr.passed]
        if failed:
            failed_names = ", ".join(cr.name for cr in failed)
            print(f"Acceptance criteria FAILED: {failed_names}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
