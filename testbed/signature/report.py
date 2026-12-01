"""Table and CSV reporting for V1-7 signature check."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path

from testbed.signature.measure import SignatureResult

CSV_FILENAME = "signature_check.csv"
CSV_COLUMNS = (
    "fault_type",
    "status",
    "measured",
    "threshold",
    "pre_window_s",
    "fault_window_s",
    "reason",
)


def format_report_table(results: Sequence[SignatureResult]) -> str:
    """Format a human-readable summary table and informational notes."""
    lines = [
        (
            "V1-7 Signature Check Results (note: first fault uses 600s pre-onset window; "
            "later faults reuse 120s post-reset settle window):"
        ),
        f"{'Fault':<18} {'Status':<8} {'Pre(s)':>6} {'Run(s)':>6}  {'Measured':<34} {'Threshold'}",
        "-" * 110,
    ]
    vis_notes: list[str] = []
    for r in results:
        lines.append(
            f"{r.fault_type.value:<18} {r.status:<8} {r.pre_window_s:>6.0f} "
            f"{r.fault_window_s:>6.0f}  {r.measured_summary:<34} {r.threshold_summary}"
        )
        if r.cpu_visibility_note:
            vis_notes.append(r.cpu_visibility_note)

    for note in vis_notes:
        lines.append(f"INFO: {note}")
    return "\n".join(lines)


def write_report_csv(
    results: Sequence[SignatureResult],
    output_path: Path,
    repo_root: Path | None = None,
) -> Path:
    """Write signature check results to evaluation/signature_check.csv safely."""
    root = (
        repo_root
        if repo_root is not None
        else Path(__file__).resolve().parent.parent.parent
    )
    eval_dir = (root / "evaluation").resolve()
    resolved_out = output_path.resolve()

    if not resolved_out.is_relative_to(eval_dir):
        raise ValueError(
            f"Refusing to write CSV outside evaluation directory '{eval_dir}': {resolved_out}"
        )
    if resolved_out.name != CSV_FILENAME:
        raise ValueError(
            f"Refusing unexpected CSV filename '{resolved_out.name}'; expected '{CSV_FILENAME}'"
        )

    eval_dir.mkdir(parents=True, exist_ok=True)
    with resolved_out.open("w", encoding="utf-8", newline="") as handle:
        handle.write("# VM output, pasted by developer\n")
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for r in results:
            writer.writerow(
                [
                    r.fault_type.value,
                    r.status,
                    r.measured_summary,
                    r.threshold_summary,
                    f"{r.pre_window_s:.0f}",
                    f"{r.fault_window_s:.0f}",
                    r.reason,
                ]
            )
    return resolved_out
