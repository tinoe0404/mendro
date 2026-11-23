"""Text formatting and CSV output for synthetic detection reports.

Converts Report domain models into structured terminal reports and machine-readable
long-format CSV files. No matplotlib or plotting dependencies.
"""

from __future__ import annotations

import csv
import importlib.metadata
from collections.abc import Sequence
from pathlib import Path

from mendro.detector.report import (
    REPORT_MODES,
    CriterionResult,
    Report,
)

__all__ = ["build_csv_rows", "format_text", "write_csv"]

CSV_HEADER: list[str] = ["section", "mode", "subject", "seed", "metric", "value"]
HEADER_SENTENCE: str = (
    "SYNTHETIC DATA. Not final. service_down and config_error signatures are placeholders until V1."
)


def _format_time(val: float | None) -> str:
    """Format seconds with 1 decimal place, or n/a."""
    return f"{val:.1f}s" if val is not None else "n/a"


def _format_rate(val: float | None) -> str:
    """Format rate with 3 decimal places, or n/a."""
    return f"{val:.3f}" if val is not None else "n/a"


def _format_pct(val: float | None) -> str:
    """Format percentage with 1 decimal place, or n/a."""
    return f"{val * 100.0:.1f}%" if val is not None else "n/a"


def format_text(report: Report, criteria_results: Sequence[CriterionResult] = ()) -> str:
    """Format Report into human-readable plain text with fixed-width tables."""
    lines: list[str] = []

    # 1. Header and Metadata
    lines.append("=" * 80)
    lines.append("MENDRO DETECTION EVALUATION REPORT")
    lines.append("=" * 80)
    lines.append(HEADER_SENTENCE)
    lines.append("")

    cfg = report.config
    det_s = cfg.detector_settings
    sim_hours = (cfg.normal_samples * cfg.interval_s) / 3600.0
    train_hours = (cfg.train_samples * cfg.interval_s) / 3600.0

    try:
        np_ver = importlib.metadata.version("numpy")
    except importlib.metadata.PackageNotFoundError:
        # Fall back to 'unknown' if numpy package metadata is not discovered
        np_ver = "unknown"
    try:
        skl_ver = importlib.metadata.version("scikit-learn")
    except importlib.metadata.PackageNotFoundError:
        # Fall back to 'unknown' if scikit-learn package metadata is not discovered
        skl_ver = "unknown"

    m_sum = report.summary.modes.get("model_plus_limits")
    mean_low = m_sum.mean_lower_threshold if m_sum else 0.0
    mean_upp = m_sum.mean_upper_threshold if m_sum else 0.0

    lines.append("Configuration Summary:")
    lines.append(f"  Seeds: {cfg.seeds} (base_seed={cfg.base_seed})")
    lines.append(
        f"  Training: {cfg.train_samples} samples "
        f"({train_hours:.1f} h at {cfg.interval_s:.1f}s interval)"
    )
    lines.append(
        f"  Held-out Normal: {cfg.normal_samples} samples "
        f"({sim_hours:.1f} h at {cfg.interval_s:.1f}s interval)"
    )
    lines.append(
        f"  Fault Episodes: {cfg.fault_samples} samples (onset: {cfg.fault_onset_index}, "
        f"duration: {cfg.fault_duration_samples})"
    )
    lines.append(
        f"  Threshold Percentiles: lower={det_s.lower_percentile}%, upper={det_s.upper_percentile}%"
    )
    lines.append(
        f"  Persistence Window: {det_s.persistence_m}-of-{det_s.persistence_n} "
        f"(clear: {det_s.clear_samples})"
    )
    lim = report.limits
    lines.append(
        f"  Fixed limits: cpu {lim.cpu_pct:.1f}%, ram {lim.ram_pct:.1f}%, "
        f"disk {lim.disk_pct:.1f}%, growth {lim.disk_growth_pct_per_min:.1f}%/min"
    )
    lines.append(f"  Mean thresholds: lower={mean_low:.4f}, upper={mean_upp:.4f}")
    lines.append(f"  Versions: numpy={np_ver}, scikit-learn={skl_ver}")
    lines.append("")

    # 2. Table 1: Detections per Fault and Mode
    lines.append("-" * 80)
    lines.append("1. Detections per Fault and Mode")
    lines.append("-" * 80)
    header_t1 = (
        f"{'Fault':<17} {'Mode':<18} {'Attrib.':<8} {'Raw':<8} "
        f"{'Sources (M/L/None)':<20} {'Time to Open':<18} {'Time to Ready':<18}"
    )
    lines.append(header_t1)
    lines.append("-" * 115)

    for ft in report.summary.faults:
        for mode in REPORT_MODES:
            fsum = report.summary.faults[ft][mode]
            srcs = fsum.ready_source_counts
            src_str = f"{srcs.get('model', 0)} / {srcs.get('limit', 0)} / {srcs.get('none', 0)}"

            if (
                fsum.time_to_open_min is not None
                and fsum.time_to_open_max is not None
                and fsum.time_to_open_median is not None
            ):
                t_open_str = (
                    f"{_format_time(fsum.time_to_open_min)}/"
                    f"{_format_time(fsum.time_to_open_median)}/"
                    f"{_format_time(fsum.time_to_open_max)}"
                )
            else:
                t_open_str = "n/a"

            if (
                fsum.time_to_ready_min is not None
                and fsum.time_to_ready_max is not None
                and fsum.time_to_ready_median is not None
            ):
                t_ready_str = (
                    f"{_format_time(fsum.time_to_ready_min)}/"
                    f"{_format_time(fsum.time_to_ready_median)}/"
                    f"{_format_time(fsum.time_to_ready_max)}"
                )
            else:
                t_ready_str = "n/a"

            line = (
                f"{ft.value:<17} {mode:<18} {_format_rate(fsum.detection_rate):<8} "
                f"{_format_rate(fsum.raw_ready_rate):<8} {src_str:<20} "
                f"{t_open_str:<18} {t_ready_str:<18}"
            )
            lines.append(line)
    lines.append("")

    # 3. Table 2: Score Saturation per Fault (Model Mode)
    lines.append("-" * 80)
    lines.append("2. Anomaly Score Saturation per Fault (Model Mode)")
    lines.append("-" * 80)
    header_t2 = (
        f"{'Fault':<17} {'Fault Med':<10} {'Ctrl Med':<10} {'Fault p95':<10} "
        f"{'Ctrl p95':<10} {'F > Lower':<10} {'C > Lower':<10} {'F > Upper':<10} {'C > Upper':<10}"
    )
    lines.append(header_t2)
    lines.append("-" * 97)

    for ft in report.summary.faults:
        fsum = report.summary.faults[ft]["model_plus_limits"]
        f_low = _format_pct(fsum.fault_above_lower)
        c_low = _format_pct(fsum.control_above_lower)
        f_upp = _format_pct(fsum.fault_above_upper)
        c_upp = _format_pct(fsum.control_above_upper)
        line = (
            f"{ft.value:<17} "
            f"{fsum.fault_median_score:<10.4f} {fsum.control_median_score:<10.4f} "
            f"{fsum.fault_p95_score:<10.4f} {fsum.control_p95_score:<10.4f} "
            f"{f_low:<10} {c_low:<10} {f_upp:<10} {c_upp:<10}"
        )
        lines.append(line)
    lines.append(f"  (Reference thresholds: lower={mean_low:.4f}, upper={mean_upp:.4f})")
    lines.append("")

    # 4. Table 3: False Alarms and Rate Statistics per Mode
    lines.append("-" * 80)
    lines.append("3. False Alarms and Rate Statistics per Mode")
    lines.append("-" * 80)
    header_t3 = (
        f"{'Mode':<18} {'Opens/h (mean/max)':<20} {'Ready/h (mean/max)':<20} "
        f"{'Ready (Lim/Mod)':<16} {'In-sample (L/U)':<17} {'Held-out (L/U)':<17}"
    )
    lines.append(header_t3)
    lines.append("-" * 110)

    for mode in REPORT_MODES:
        ms = report.summary.modes[mode]
        op_str = f"{ms.mean_opens_per_hour:.3f} / {ms.max_opens_per_hour:.3f}"
        rd_str = f"{ms.mean_readys_per_hour:.3f} / {ms.max_readys_per_hour:.3f}"
        lm_str = f"{ms.total_readys_by_limit} / {ms.total_readys_by_model}"
        in_str = (
            f"{_format_pct(ms.mean_in_sample_above_lower)} / "
            f"{_format_pct(ms.mean_in_sample_above_upper)}"
        )
        ho_str = (
            f"{_format_pct(ms.mean_held_out_above_lower)} / "
            f"{_format_pct(ms.mean_held_out_above_upper)}"
        )

        line = f"{mode:<18} {op_str:<20} {rd_str:<20} {lm_str:<16} {in_str:<17} {ho_str:<17}"
        lines.append(line)
    lines.append("")

    # 5. Table 4: Acceptance Criteria Evaluation
    lines.append("-" * 80)
    lines.append("4. Acceptance Criteria Evaluation")
    lines.append("-" * 80)
    if not criteria_results:
        lines.append("No pass criteria set (decision D11).")
    else:
        for res in criteria_results:
            status = "PASS" if res.passed else "FAIL"
            src_tag = (
                f" (evaluated against {res.source})" if res.source in ("replay", "static") else ""
            )
            obs_str = f"observed: {res.observed:.3f}, limit: {res.limit:.3f}"
            lines.append(f"  {res.name}: {status} ({obs_str}){src_tag}")
    lines.append("")

    # 6. Table 5: Retrain-aware Replay
    if report.replay is not None and report.replay.seeds:
        lines.append("-" * 80)
        lines.append(
            f"5. Retrain-aware Replay ({len(report.replay.seeds)} seeds, "
            f"margin={report.config.detector_settings.exclusion_margin_s:.1f}s)"
        )
        lines.append("-" * 80)
        header_t5 = (
            f"{'Seed':<6} {'Retrains (OK/Starv)':<22} {'Opens/h (tot)':<16} "
            f"{'Ready/h (tot)':<16} {'Flagged (%)':<13} {'Final Thresh (L/U)':<22}"
        )
        lines.append(header_t5)
        lines.append("-" * 97)
        for s in report.replay.seeds:
            ret_str = f"{s.retrains_succeeded} / {s.retrains_starved}"
            op_str = f"{s.opens_per_hour:.3f} ({s.opens})"
            rd_str = f"{s.readys_per_hour:.3f} ({s.readys})"
            fl_str = _format_pct(s.flagged_share)
            if s.final_lower_threshold is not None and s.final_upper_threshold is not None:
                th_str = f"{s.final_lower_threshold:.4f} / {s.final_upper_threshold:.4f}"
            else:
                th_str = "n/a"
            row = (
                f"{s.seed_index:<6} {ret_str:<22} {op_str:<16} "
                f"{rd_str:<16} {fl_str:<13} {th_str:<22}"
            )
            lines.append(row)
        lines.append("-" * 97)
        worst_op = f"{report.replay.worst_opens_per_hour:.3f}"
        worst_rd = f"{report.replay.worst_readys_per_hour:.3f}"
        mean_op = f"{report.replay.mean_opens_per_hour:.3f}"
        mean_rd = f"{report.replay.mean_readys_per_hour:.3f}"
        lines.append(f"{'Worst:':<6} {'':<22} {worst_op:<16} {worst_rd:<16}")
        lines.append(f"{'Mean:':<6} {'':<22} {mean_op:<16} {mean_rd:<16}")
        lines.append("")

    return "\n".join(lines)


def build_csv_rows(report: Report) -> list[tuple[str, str, str, str, str, str]]:
    """Build long-format rows for CSV output."""
    rows: list[tuple[str, str, str, str, str, str]] = []

    # 1. Per-seed fault metrics
    for run in report.seed_runs:
        s_idx = str(run.seed_index)
        for ft in run.faults:
            for mode in REPORT_MODES:
                fm = run.faults[ft][mode]
                rows.append(("fault", mode, ft.value, s_idx, "detected", str(fm.detected)))
                rows.append(("fault", mode, ft.value, s_idx, "ready_raw", str(fm.ready_raw)))
                rows.append(
                    (
                        "fault",
                        mode,
                        ft.value,
                        s_idx,
                        "control_ready_in_window",
                        str(fm.control_ready_in_window),
                    )
                )
                rows.append(
                    (
                        "fault",
                        mode,
                        ft.value,
                        s_idx,
                        "time_to_open_s",
                        repr(fm.time_to_open_s) if fm.time_to_open_s is not None else "",
                    )
                )
                rows.append(
                    (
                        "fault",
                        mode,
                        ft.value,
                        s_idx,
                        "time_to_ready_s",
                        repr(fm.time_to_ready_s) if fm.time_to_ready_s is not None else "",
                    )
                )
                rows.append(
                    (
                        "fault",
                        mode,
                        ft.value,
                        s_idx,
                        "ready_source",
                        fm.ready_source.value if fm.ready_source is not None else "",
                    )
                )
                rows.append(("fault", mode, ft.value, s_idx, "recovered", str(fm.recovered)))
                rows.append(
                    (
                        "fault",
                        mode,
                        ft.value,
                        s_idx,
                        "model_share",
                        repr(fm.model_share) if fm.model_share is not None else "",
                    )
                )

        # 2. Per-seed normal metrics
        for mode in REPORT_MODES:
            nm = run.normal[mode]
            rows.append(("normal", mode, "held_out", s_idx, "hours", repr(nm.hours)))
            rows.append(("normal", mode, "held_out", s_idx, "opens", str(nm.opens)))
            rows.append(("normal", mode, "held_out", s_idx, "readys", str(nm.readys)))
            rows.append(
                ("normal", mode, "held_out", s_idx, "opens_per_hour", repr(nm.opens_per_hour))
            )
            rows.append(
                ("normal", mode, "held_out", s_idx, "readys_per_hour", repr(nm.readys_per_hour))
            )
            rows.append(
                ("normal", mode, "held_out", s_idx, "above_lower_share", repr(nm.above_lower_share))
            )
            rows.append(
                ("normal", mode, "held_out", s_idx, "above_upper_share", repr(nm.above_upper_share))
            )
            rows.append(
                ("normal", mode, "held_out", s_idx, "readys_by_limit", str(nm.readys_by_limit))
            )
            rows.append(
                ("normal", mode, "held_out", s_idx, "readys_by_model", str(nm.readys_by_model))
            )
            rows.append(
                (
                    "normal",
                    mode,
                    "held_out",
                    s_idx,
                    "model_share",
                    repr(nm.model_share) if nm.model_share is not None else "",
                )
            )

        # 3. Per-seed saturation metrics
        for ft in run.saturation:
            for side in ("fault", "control"):
                ws = run.saturation[ft][side]
                subj = f"{ft.value}_{side}"
                rows.append(("saturation", "model", subj, s_idx, "median", repr(ws.median)))
                rows.append(("saturation", "model", subj, s_idx, "p95", repr(ws.p95)))
                rows.append(("saturation", "model", subj, s_idx, "max_score", repr(ws.max_score)))
                rows.append(
                    (
                        "saturation",
                        "model",
                        subj,
                        s_idx,
                        "above_lower_share",
                        repr(ws.above_lower_share),
                    )
                )
                rows.append(
                    (
                        "saturation",
                        "model",
                        subj,
                        s_idx,
                        "above_upper_share",
                        repr(ws.above_upper_share),
                    )
                )

    # 4. Summary metrics (seed="all")
    for ft in report.summary.faults:
        for mode in REPORT_MODES:
            fsum = report.summary.faults[ft][mode]
            rows.append(
                ("summary", mode, ft.value, "all", "detection_rate", repr(fsum.detection_rate))
            )
            rows.append(
                ("summary", mode, ft.value, "all", "raw_ready_rate", repr(fsum.raw_ready_rate))
            )
            rows.append(
                (
                    "summary",
                    mode,
                    ft.value,
                    "all",
                    "time_to_open_median",
                    repr(fsum.time_to_open_median) if fsum.time_to_open_median is not None else "",
                )
            )
            rows.append(
                (
                    "summary",
                    mode,
                    ft.value,
                    "all",
                    "time_to_ready_median",
                    repr(fsum.time_to_ready_median)
                    if fsum.time_to_ready_median is not None
                    else "",
                )
            )
            rows.append(
                (
                    "summary",
                    mode,
                    ft.value,
                    "all",
                    "fault_median_score",
                    repr(fsum.fault_median_score),
                )
            )
            rows.append(
                (
                    "summary",
                    mode,
                    ft.value,
                    "all",
                    "control_median_score",
                    repr(fsum.control_median_score),
                )
            )

    for mode in REPORT_MODES:
        msum = report.summary.modes[mode]
        rows.append(
            (
                "summary",
                mode,
                "normal",
                "all",
                "mean_opens_per_hour",
                repr(msum.mean_opens_per_hour),
            )
        )
        rows.append(
            ("summary", mode, "normal", "all", "max_opens_per_hour", repr(msum.max_opens_per_hour))
        )
        rows.append(
            (
                "summary",
                mode,
                "normal",
                "all",
                "mean_readys_per_hour",
                repr(msum.mean_readys_per_hour),
            )
        )
        rows.append(
            (
                "summary",
                mode,
                "normal",
                "all",
                "max_readys_per_hour",
                repr(msum.max_readys_per_hour),
            )
        )

    # 5. Replay metrics
    if report.replay is not None:
        for s in report.replay.seeds:
            s_idx = str(s.seed_index)
            rows.append(
                (
                    "replay",
                    "model_plus_limits",
                    "replay",
                    s_idx,
                    "opens_per_hour",
                    str(s.opens_per_hour),
                )
            )
            rows.append(
                (
                    "replay",
                    "model_plus_limits",
                    "replay",
                    s_idx,
                    "readys_per_hour",
                    str(s.readys_per_hour),
                )
            )
            rows.append(("replay", "model_plus_limits", "replay", s_idx, "opens", str(s.opens)))
            rows.append(("replay", "model_plus_limits", "replay", s_idx, "readys", str(s.readys)))
            rows.append(
                (
                    "replay",
                    "model_plus_limits",
                    "replay",
                    s_idx,
                    "retrains_succeeded",
                    str(s.retrains_succeeded),
                )
            )
            rows.append(
                (
                    "replay",
                    "model_plus_limits",
                    "replay",
                    s_idx,
                    "retrains_starved",
                    str(s.retrains_starved),
                )
            )
            rows.append(
                (
                    "replay",
                    "model_plus_limits",
                    "replay",
                    s_idx,
                    "flagged_share",
                    str(s.flagged_share),
                )
            )
            if s.final_lower_threshold is not None:
                rows.append(
                    (
                        "replay",
                        "model_plus_limits",
                        "replay",
                        s_idx,
                        "final_lower_threshold",
                        str(s.final_lower_threshold),
                    )
                )
            if s.final_upper_threshold is not None:
                rows.append(
                    (
                        "replay",
                        "model_plus_limits",
                        "replay",
                        s_idx,
                        "final_upper_threshold",
                        str(s.final_upper_threshold),
                    )
                )
        rep = report.replay
        rows.append(
            (
                "replay",
                "model_plus_limits",
                "replay",
                "all",
                "worst_opens_per_hour",
                str(rep.worst_opens_per_hour),
            )
        )
        rows.append(
            (
                "replay",
                "model_plus_limits",
                "replay",
                "all",
                "worst_readys_per_hour",
                str(rep.worst_readys_per_hour),
            )
        )
        rows.append(
            (
                "replay",
                "model_plus_limits",
                "replay",
                "all",
                "mean_opens_per_hour",
                str(rep.mean_opens_per_hour),
            )
        )
        rows.append(
            (
                "replay",
                "model_plus_limits",
                "replay",
                "all",
                "mean_readys_per_hour",
                str(rep.mean_readys_per_hour),
            )
        )
        rows.append(
            (
                "replay",
                "model_plus_limits",
                "replay",
                "all",
                "total_starved",
                str(rep.total_starved),
            )
        )
        rows.append(
            (
                "replay",
                "model_plus_limits",
                "replay",
                "all",
                "total_succeeded",
                str(rep.total_succeeded),
            )
        )

    return rows


def write_csv(path: str | Path, report: Report) -> None:
    """Write long-format report metrics to CSV, creating parent directories if needed."""
    csv_path = Path(path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    rows = build_csv_rows(report)
    with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADER)
        writer.writerows(rows)
