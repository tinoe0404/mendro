"""Matplotlib figures generation for synthetic detection reports.

Constructs publication-quality diagnostic plots for each evaluated fault shape
using Figure directly, without importing matplotlib.pyplot (thread-safe, no global state).
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

if "MPLCONFIGDIR" not in os.environ:
    os.environ["MPLCONFIGDIR"] = "/tmp/matplotlib"

from matplotlib.figure import Figure

from mendro.detector.report import FigureArtifact

__all__ = ["write_figures"]


def _plot_artifact(artifact: FigureArtifact, out_path: Path) -> None:
    """Render a two-subplot figure for a single fault episode and write to PNG."""
    fig = Figure(figsize=(10, 6))
    ax1, ax2 = fig.subplots(2, 1, sharex=True)

    t0 = artifact.timestamps[0] if artifact.timestamps else 0.0
    rel_ts = [t - t0 for t in artifact.timestamps]

    # --- Top Subplot: Anomaly Scores ---
    ax1.plot(
        rel_ts,
        artifact.fault_scores,
        color="black",
        linewidth=1.2,
        label="Fault run score",
    )
    if artifact.control_scores:
        ax1.plot(
            rel_ts,
            artifact.control_scores,
            color="#666666",
            linestyle=":",
            linewidth=1.0,
            label="Control run score",
        )

    # Threshold horizontal lines
    ax1.axhline(
        artifact.lower_threshold,
        color="#777777",
        linestyle="--",
        linewidth=1.0,
        label=f"Lower threshold ({artifact.lower_threshold:.4f})",
    )
    ax1.axhline(
        artifact.upper_threshold,
        color="#333333",
        linestyle="-.",
        linewidth=1.0,
        label=f"Upper threshold ({artifact.upper_threshold:.4f})",
    )

    # Shaded fault window (light-blue accent #4A90E2)
    onset_rel = artifact.onset_ts - t0
    end_rel = artifact.end_ts - t0
    ax1.axvspan(
        onset_rel,
        end_rel,
        color="#4A90E2",
        alpha=0.25,
        label="Fault window",
    )
    ax2.axvspan(
        onset_rel,
        end_rel,
        color="#4A90E2",
        alpha=0.25,
    )

    # Shaded incident open spans (if any)
    for span_start, span_end in artifact.incident_spans:
        ax1.axvspan(
            span_start - t0,
            span_end - t0,
            color="#D8D8D8",
            alpha=0.35,
        )

    # Markers for OPENED events
    for ts, score, source in artifact.opened_markers:
        marker = "o" if source == "MODEL" else "^"
        ax1.scatter(
            [ts - t0],
            [score],
            marker=marker,
            facecolors="none",
            edgecolors="black",
            s=70,
            linewidths=1.5,
            zorder=5,
            label=f"OPENED ({source})",
        )

    # Markers for READY events
    for ts, score, source in artifact.ready_markers:
        marker = "s" if source == "MODEL" else "v"
        ax1.scatter(
            [ts - t0],
            [score],
            marker=marker,
            facecolors="black",
            edgecolors="black",
            s=70,
            linewidths=1.0,
            zorder=6,
            label=f"READY ({source})",
        )

    ax1.set_ylabel("Anomaly Score")
    ax1.grid(True, linestyle=":", alpha=0.6)

    # De-duplicate legend handles and labels
    handles, labels = ax1.get_legend_handles_labels()
    by_label = dict(zip(labels, handles, strict=False))
    ax1.legend(by_label.values(), by_label.keys(), loc="upper left", fontsize=8, framealpha=0.85)

    # --- Bottom Subplot: Primary Physical Metric ---
    if artifact.metric_values:
        ax2.plot(
            rel_ts,
            artifact.metric_values,
            color="black",
            linewidth=1.2,
            label=artifact.metric_name or "Metric value",
        )
    if artifact.metric_limit is not None:
        ax2.axhline(
            artifact.metric_limit,
            color="#990000",
            linestyle="--",
            linewidth=1.2,
            label=f"Limit ({artifact.metric_limit:.1f}%)",
        )

    ax2.set_xlabel("Time from Episode Start (seconds)")
    ax2.set_ylabel(artifact.metric_name or "Physical Metric")
    ax2.grid(True, linestyle=":", alpha=0.6)
    handles2, labels2 = ax2.get_legend_handles_labels()
    by_label2 = dict(zip(labels2, handles2, strict=False))
    ax2.legend(by_label2.values(), by_label2.keys(), loc="upper left", fontsize=8, framealpha=0.85)

    # Title with outcome and details
    time_str = f"{artifact.time_to_open_s:.1f}s" if artifact.time_to_open_s is not None else "n/a"
    title = (
        f"Fault: {artifact.fault_type.value} (Seed {artifact.seed_index}) | "
        f"Outcome: {artifact.outcome} | "
        f"Time to Open: {time_str} | "
        f"Source: {artifact.source}"
    )
    fig.suptitle(title, fontsize=11, fontweight="bold", y=0.98)

    fig.tight_layout()
    fig.savefig(out_path, dpi=120, bbox_inches="tight")
    fig.clear()


def write_figures(artifacts: Sequence[FigureArtifact], out_dir: str | Path) -> list[Path]:
    """Generate and write one PNG figure per fault artifact.

    Args:
        artifacts: Sequence of FigureArtifact objects to plot.
        out_dir: Target directory path. Created if not existing.

    Returns:
        List of Paths to the generated PNG files.
    """
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for art in artifacts:
        filename = f"detector_{art.fault_type.value}.png"
        out_path = target_dir / filename
        _plot_artifact(art, out_path)
        written.append(out_path)

    return written
