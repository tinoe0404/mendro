"""Integration tests for the full collector → detector pipeline.

Uses FakeReader, FakeClock, and a file-backed SqliteSampleRepository to exercise
build_pipeline end-to-end without a scheduler.  Every tick is called directly
through CollectorService.tick().
"""

from __future__ import annotations

import contextlib
import logging
import sqlite3
from pathlib import Path

import pytest

from mendro.collector.collector import Collector
from mendro.collector.fakes import FakeReader, make_reading
from mendro.collector.fanout import FanOutExporter
from mendro.collector.ports import RawReading
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings, DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.flags import DetectorFlags
from mendro.detector.limits import FixedLimits
from mendro.detector.retrain import Retrainer
from mendro.detector.service import DetectorService
from mendro.detector.step import DetectionStep
from mendro.detector.types import DetectionMode
from mendro.models.clock import FakeClock
from mendro.storage.sample_repository import SqliteSampleRepository
from mendro.storage.schema import (
    COL_ANOMALY_SCORE,
    COL_DETECTION_LEVEL,
    COL_TS,
    TABLE_METRIC_SAMPLE,
)

# ---------------------------------------------------------------------------
# Shared test constants
# ---------------------------------------------------------------------------

_THRESHOLDS = {
    "cpu_pct": 90.0,
    "ram_pct": 90.0,
    "disk_pct": 95.0,
    "disk_growth_pct_per_min": 50.0,
}

# Fast detector settings for integration tests: low min_train_samples so cold
# start exits after a reasonable number of ticks, tight persistence window.
_DET_SETTINGS = DetectorSettings(
    min_train_samples=100,
    persistence_m=1,
    persistence_n=1,
    clear_samples=5,
    n_estimators=50,
    seed=42,
    exclusion_margin_s=60.0,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _Counter:
    """Per-test monotonic counter providing variation in generated readings."""

    def __init__(self) -> None:
        self._n = 0

    def next(self) -> int:
        self._n += 1
        return self._n


def _varied_normal(ctr: _Counter) -> RawReading:
    """Normal-range reading with per-tick variation to avoid constant features."""
    n = ctr.next()
    return make_reading(
        cpu_pct=10.0 + (n % 5),
        ram_pct=20.0 + (n % 3),
        disk_pct=30.0 + (n % 4),
        net_bytes_total=1000 + n * 100,
    )


def _varied_breach(ctr: _Counter) -> RawReading:
    """Reading breaching cpu_pct fixed limit (90) with variation elsewhere."""
    n = ctr.next()
    return make_reading(
        cpu_pct=90.0,
        ram_pct=20.0 + (n % 3),
        disk_pct=30.0 + (n % 4),
        net_bytes_total=1000 + n * 100,
    )


def _build_test_pipeline(
    db_path: Path,
    clock: FakeClock,
    reader: FakeReader,
    stack: contextlib.ExitStack,
    det_settings: DetectorSettings | None = None,
) -> tuple[CollectorService, DetectorService, Detector, SqliteSampleRepository]:
    """Build a Pipeline manually from test doubles, mirroring build_pipeline wiring."""
    det = det_settings or _DET_SETTINGS
    col_settings = CollectorSettings(otel_enabled=False, db_path=str(db_path))

    repo = SqliteSampleRepository(db_path=str(db_path))
    stack.enter_context(repo)

    limits = FixedLimits.from_thresholds(_THRESHOLDS)
    detector = Detector.from_settings(settings=det, limits=limits)
    flags = DetectorFlags(detector)

    detection_step = DetectionStep(detector=detector, sink=repo)
    fanout = FanOutExporter([detection_step])

    collector = Collector.from_settings(
        settings=col_settings, reader=reader, clock=clock, flags=flags
    )
    collector_service = CollectorService(
        collector=collector,
        store=repo,
        clock=clock,
        settings=col_settings,
        exporter=fanout,
        pruner=repo,
    )

    retrainer = Retrainer(source=repo, settings=det, clock=clock)
    detector_service = DetectorService(
        detector=detector, retrainer=retrainer, clock=clock, settings=det
    )

    return collector_service, detector_service, detector, repo


def _warmup_tick(
    col_svc: CollectorService, clock: FakeClock, reader: FakeReader, ctr: _Counter
) -> None:
    """Execute the warm-up tick (primes reader, stores nothing)."""
    reader._sequence.append(_varied_normal(ctr))
    clock.advance(5.0)
    col_svc.tick()


def _tick_n(
    col_svc: CollectorService,
    clock: FakeClock,
    reader: FakeReader,
    ctr: _Counter,
    n: int,
    *,
    breach: bool = False,
) -> None:
    """Call tick() n times with varied readings, advancing the clock each time."""
    for _ in range(n):
        clock.advance(5.0)
        if breach:
            reader._sequence.append(_varied_breach(ctr))
        else:
            reader._sequence.append(_varied_normal(ctr))
        col_svc.tick()


def _query_detections(db_path: Path) -> list[tuple[float, float | None, int | None]]:
    """Query (timestamp, anomaly_score, detection_level) for all rows."""
    conn = sqlite3.connect(str(db_path))
    try:
        return conn.execute(
            f"SELECT {COL_TS}, {COL_ANOMALY_SCORE}, {COL_DETECTION_LEVEL} "
            f"FROM {TABLE_METRIC_SAMPLE} ORDER BY {COL_TS}"
        ).fetchall()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestColdStartPhase:
    """Cold start: no model, scores are NULL, detection_level is 0 (NORMAL)."""

    def test_cold_start_stores_null_scores(self, tmp_path: Path) -> None:
        """150 ticks in cold start produce rows with anomaly_score NULL and level 0."""
        db_path = tmp_path / "cold.db"
        clock = FakeClock(start_time=1000.0)
        ctr = _Counter()
        reader = FakeReader()

        with contextlib.ExitStack() as stack:
            col_svc, det_svc, detector, repo = _build_test_pipeline(db_path, clock, reader, stack)
            _warmup_tick(col_svc, clock, reader, ctr)
            _tick_n(col_svc, clock, reader, ctr, 150)

            assert detector.mode == DetectionMode.COLD_START

            rows = _query_detections(db_path)
            assert len(rows) == 150

            for ts, score, level in rows:
                assert score is None, f"cold start row at ts={ts} has non-NULL score"
                assert level == 0, f"cold start row at ts={ts} has level {level}"


class TestModelTransition:
    """After enough data, check() trains a model and detector enters MODEL mode."""

    def test_check_transitions_to_model_mode(self, tmp_path: Path) -> None:
        """detector_service.check() trains a model; subsequent ticks get real scores."""
        db_path = tmp_path / "transition.db"
        clock = FakeClock(start_time=1000.0)
        ctr = _Counter()
        reader = FakeReader()

        with contextlib.ExitStack() as stack:
            col_svc, det_svc, detector, repo = _build_test_pipeline(db_path, clock, reader, stack)
            _warmup_tick(col_svc, clock, reader, ctr)
            _tick_n(col_svc, clock, reader, ctr, 150)
            assert detector.mode.value == "cold_start"

            # Retrain check -> should fit model
            trained = det_svc.check()
            assert trained is True
            assert detector.mode == DetectionMode.MODEL
            assert detector.trained_at is not None

            # Feed 100 more ticks in MODEL mode
            _tick_n(col_svc, clock, reader, ctr, 100)

            rows = _query_detections(db_path)
            assert len(rows) == 250  # 150 cold + 100 model

            # Cold start rows: score NULL
            for _ts, score, _level in rows[:150]:
                assert score is None

            # Model rows: score NOT NULL, level in {0, 1, 2}
            for ts, score, level in rows[150:]:
                assert score is not None, f"model row at ts={ts} has NULL score"
                assert level in (0, 1, 2)


class TestLimitBreach:
    """Limit breach at cpu_pct=90 opens an incident with READY, then clears."""

    def test_limit_breach_opens_incident_and_clears(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Burst of limit breaches opens an incident, then normal ticks clear it."""
        db_path = tmp_path / "breach.db"
        clock = FakeClock(start_time=1000.0)
        ctr = _Counter()
        reader = FakeReader()

        with contextlib.ExitStack() as stack:
            col_svc, det_svc, detector, repo = _build_test_pipeline(db_path, clock, reader, stack)
            _warmup_tick(col_svc, clock, reader, ctr)
            _tick_n(col_svc, clock, reader, ctr, 150)
            det_svc.check()
            assert detector.mode == DetectionMode.MODEL

            # Breach tick (persistence_m=1 → OPENED + READY on first breach)
            with caplog.at_level(logging.INFO, logger="mendro.detector.step"):
                _tick_n(col_svc, clock, reader, ctr, 1, breach=True)

            step_msgs = [r.getMessage() for r in caplog.records if r.name == "mendro.detector.step"]
            assert any("OPENED" in m for m in step_msgs)
            assert any("READY_FOR_PLANNING" in m for m in step_msgs)
            assert bool(detector.incident_open) is True

            # Next sample should be flagged during_incident=True
            _tick_n(col_svc, clock, reader, ctr, 1)
            latest = repo.latest(1)
            assert latest[0].during_incident is True

            # Breach rows in DB should have detection_level=2
            rows = _query_detections(db_path)
            breach_rows = [r for r in rows if r[2] == 2]
            assert len(breach_rows) >= 1

            # Clear: 5 normal ticks (clear_samples=5)
            caplog.clear()
            with caplog.at_level(logging.INFO, logger="mendro.detector.step"):
                _tick_n(col_svc, clock, reader, ctr, 5)

            assert bool(detector.incident_open) is False
            clear_msgs = [
                r.getMessage() for r in caplog.records if r.name == "mendro.detector.step"
            ]
            assert any("CLEARED" in m for m in clear_msgs)

            # Sample collected after CLEARED returns to during_incident=False
            _tick_n(col_svc, clock, reader, ctr, 1)
            after_clear = repo.latest(1)
            assert after_clear[0].during_incident is False


class TestIsolation:
    """Failure isolation: a broken exporter first in fan-out doesn't block detection."""

    def test_failing_first_exporter_does_not_block_detection(self, tmp_path: Path) -> None:
        """A failing exporter placed before DetectionStep doesn't prevent writes."""
        db_path = tmp_path / "isolation.db"
        clock = FakeClock(start_time=1000.0)
        ctr = _Counter()
        reader = FakeReader()
        col_settings = CollectorSettings(otel_enabled=False, db_path=str(db_path))

        with contextlib.ExitStack() as stack:
            repo = SqliteSampleRepository(db_path=str(db_path))
            stack.enter_context(repo)

            limits = FixedLimits.from_thresholds(_THRESHOLDS)
            detector = Detector.from_settings(settings=_DET_SETTINGS, limits=limits)
            flags = DetectorFlags(detector)
            detection_step = DetectionStep(detector=detector, sink=repo)

            class BrokenExporter:
                def export(self, sample: object) -> None:
                    raise RuntimeError("I'm broken")

            fanout = FanOutExporter([BrokenExporter(), detection_step])

            collector = Collector.from_settings(
                settings=col_settings, reader=reader, clock=clock, flags=flags
            )
            col_svc = CollectorService(
                collector=collector,
                store=repo,
                clock=clock,
                settings=col_settings,
                exporter=fanout,
                pruner=repo,
            )

            _warmup_tick(col_svc, clock, reader, ctr)
            _tick_n(col_svc, clock, reader, ctr, 10)

            rows = _query_detections(db_path)
            assert len(rows) == 10
            for _ts, _, level in rows:
                assert level == 0  # cold start, normal → NORMAL

            stats = col_svc.stats()
            assert stats.export_failures >= 10


class TestRestart:
    """Restart: close everything, build new pipeline on same DB, check() trains."""

    def test_restart_on_existing_db_leaves_cold_start(self, tmp_path: Path) -> None:
        """After restart with existing data, check() trains immediately."""
        db_path = tmp_path / "restart.db"
        clock = FakeClock(start_time=1000.0)
        ctr = _Counter()
        reader = FakeReader()

        # First run: fill enough data for training
        with contextlib.ExitStack() as stack:
            col_svc, det_svc, detector, repo = _build_test_pipeline(db_path, clock, reader, stack)
            _warmup_tick(col_svc, clock, reader, ctr)
            _tick_n(col_svc, clock, reader, ctr, 150)
            assert detector.mode == DetectionMode.COLD_START

        # Everything closed. Second run on same DB:
        clock2 = FakeClock(start_time=2000.0)
        reader2 = FakeReader()

        with contextlib.ExitStack() as stack:
            col_svc2, det_svc2, detector2, repo2 = _build_test_pipeline(
                db_path, clock2, reader2, stack
            )
            assert detector2.mode.value == "cold_start"

            # check() reads existing data from DB → trains → MODEL
            trained = det_svc2.check()
            assert trained is True
            assert detector2.mode == DetectionMode.MODEL


class TestFlaggedSampleExclusion:
    """Samples flagged during_incident are excluded from the second run's training."""

    def test_flagged_samples_excluded_from_retraining(self, tmp_path: Path) -> None:
        """Incident-flagged samples in first run are excluded from second training."""
        db_path = tmp_path / "flagged.db"
        clock = FakeClock(start_time=1000.0)
        ctr = _Counter()
        reader = FakeReader()

        with contextlib.ExitStack() as stack:
            col_svc, det_svc, detector, repo = _build_test_pipeline(db_path, clock, reader, stack)
            _warmup_tick(col_svc, clock, reader, ctr)

            # 200 normal ticks (enough to have >100 clean after margin exclusion)
            _tick_n(col_svc, clock, reader, ctr, 200)

            # Train model so we can trigger incidents
            det_svc.check()
            assert detector.mode == DetectionMode.MODEL

            # Breach to open incident (persistence_m=1)
            _tick_n(col_svc, clock, reader, ctr, 1, breach=True)
            assert bool(detector.incident_open) is True

            # 10 more normal ticks — first ones have during_incident=True
            _tick_n(col_svc, clock, reader, ctr, 10)

        # Check flagged rows in DB
        conn = sqlite3.connect(str(db_path))
        try:
            flagged_count = conn.execute(
                f"SELECT COUNT(*) FROM {TABLE_METRIC_SAMPLE} WHERE during_incident = 1"
            ).fetchone()[0]
        finally:
            conn.close()
        assert flagged_count >= 1

        # Second run: retrain from same DB, flagged samples excluded
        clock2 = FakeClock(start_time=5000.0)
        reader2 = FakeReader()

        with contextlib.ExitStack() as stack:
            col_svc2, det_svc2, detector2, repo2 = _build_test_pipeline(
                db_path, clock2, reader2, stack
            )
            trained = det_svc2.check()
            assert trained is True
            assert detector2.mode == DetectionMode.MODEL

            stats = det_svc2.stats()
            assert stats.retrain_successes == 1

            # Model has thresholds — trained on clean data
            assert detector2.thresholds is not None
