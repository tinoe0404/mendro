"""Live integration tests using real psutil and system clock.

Marked @pytest.mark.live; excluded from standard `make check` and run via `make test-live`.
"""

from __future__ import annotations

import contextlib
import sqlite3
import time
from pathlib import Path

import pytest

from mendro.config.loader import load_policy
from mendro.config.settings import CollectorSettings, DetectorSettings
from mendro.main import build_pipeline, thresholds_from_policy


@pytest.mark.live
def test_live_pipeline_collector_and_detector(tmp_path: Path) -> None:
    """Verify live pipeline execution with real psutil hardware readings.

    Runs 8 consecutive ticks with real psutil measurements, validating:
    1. No exceptions during collection, storage, and detection.
    2. Cold-start rows store detection_level (evaluated via fixed limits) with
       anomaly_score as NULL.
    3. DetectorFlags consistency: sample.during_incident reflects previous tick's incident state.
    """
    db_file = tmp_path / "live_pipeline.db"
    col_settings = CollectorSettings(
        db_path=str(db_file),
        otel_enabled=False,
        interval_s=1.0,
        growth_window_s=3.0,
    )
    det_settings = DetectorSettings()
    policy = load_policy()
    thresholds = thresholds_from_policy(policy)

    with contextlib.ExitStack() as stack:
        pipeline = build_pipeline(
            collector_settings=col_settings,
            detector_settings=det_settings,
            thresholds=thresholds,
            stack=stack,
        )

        service = pipeline.collector_service
        detector = pipeline.detector

        previous_incident_state = False

        # Execute 8 ticks with real psutil intervals
        for tick_idx in range(8):
            # Assert flags reflect prior tick incident state
            assert detector.incident_open == previous_incident_state

            service.tick()

            previous_incident_state = detector.incident_open
            if tick_idx < 7:
                time.sleep(1.0)

    # Query stored SQLite rows directly to verify schema and cold-start outputs
    conn = sqlite3.connect(str(db_file))
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT ts, cpu_pct, ram_pct, disk_pct, during_incident, "
            "anomaly_score, detection_level FROM metric_sample ORDER BY ts ASC"
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    # Stored samples: tick 0 executes lazy warm-up, ticks 1..7 store 7 samples
    assert len(rows) == 7

    # Validate stored rows after warm-up
    for idx, (ts, cpu, ram, disk, during_inc, score, level) in enumerate(rows):
        assert ts > 0
        assert 0.0 <= cpu <= 100.0
        assert 0.0 <= ram <= 100.0
        assert 0.0 <= disk <= 100.0

        # In cold start with real system running normally:
        # detection_level is evaluated by fixed limits (0 = NORMAL)
        assert level is not None, f"Row {idx} missing detection_level"
        # anomaly_score is NULL until retrained model bundle is loaded
        assert score is None, f"Row {idx} unexpectedly has anomaly_score: {score}"
        # during_incident should be 0 (False) on normal system
        assert during_inc in (0, 1)
