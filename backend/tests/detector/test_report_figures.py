"""Tests for matplotlib report figure generation."""

from __future__ import annotations

import sys
from pathlib import Path

from mendro.detector.report import FigureArtifact
from mendro.detector.report_figures import write_figures
from mendro.models import FaultType

PNG_MAGIC_BYTES = b"\x89PNG\r\n\x1a\n"


def _make_dummy_artifact(ft: FaultType) -> FigureArtifact:
    """Create a minimal FigureArtifact for testing."""
    ts = [1000.0 + i * 5.0 for i in range(50)]
    f_scores = [0.05 + 0.01 * (i % 10) for i in range(50)]
    c_scores = [0.05 for _ in range(50)]
    return FigureArtifact(
        fault_type=ft,
        timestamps=ts,
        fault_scores=f_scores,
        control_scores=c_scores,
        lower_threshold=0.10,
        upper_threshold=0.15,
        onset_ts=1050.0,
        end_ts=1150.0,
        incident_spans=[(1060.0, 1100.0)],
        ready_markers=[(1070.0, 0.12, "MODEL")],
        opened_markers=[(1060.0, 0.11, "MODEL")],
        seed_index=0,
        outcome="ATTRIBUTABLE",
        time_to_open_s=10.0,
        source="MODEL",
        metric_name="CPU Used (%)",
        metric_values=[15.0 + i * 0.5 for i in range(50)],
        metric_limit=90.0,
    )


def test_write_figures_creates_pngs_without_pyplot(tmp_path: Path) -> None:
    artifacts = [
        _make_dummy_artifact(FaultType.DISK_TEMP_FILES),
        _make_dummy_artifact(FaultType.DISK_LOGS),
        _make_dummy_artifact(FaultType.MEMORY_LEAK),
        _make_dummy_artifact(FaultType.SERVICE_DOWN),
        _make_dummy_artifact(FaultType.CONFIG_ERROR),
    ]

    out_dir = tmp_path / "figures"
    written_paths = write_figures(artifacts, out_dir)

    # 1. Output directory was created and returned 5 paths
    assert out_dir.is_dir()
    assert len(written_paths) == 5

    # 2. Each file exists, non-empty, and has PNG magic bytes
    for ft in (
        FaultType.DISK_TEMP_FILES,
        FaultType.DISK_LOGS,
        FaultType.MEMORY_LEAK,
        FaultType.SERVICE_DOWN,
        FaultType.CONFIG_ERROR,
    ):
        expected_name = f"detector_{ft.value}.png"
        png_path = out_dir / expected_name
        assert png_path.exists(), f"Missing {expected_name}"
        assert png_path.stat().st_size > 0
        with open(png_path, "rb") as f:
            header = f.read(8)
            assert header == PNG_MAGIC_BYTES, f"Invalid PNG magic bytes in {expected_name}"

    # 3. CRITICAL: matplotlib.pyplot must never be imported
    assert "matplotlib.pyplot" not in sys.modules, "matplotlib.pyplot must NEVER be imported"
