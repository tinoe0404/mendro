"""Tests for DetectionStep."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from mendro.collector.fakes import make_sample
from mendro.collector.ports import SampleExporter
from mendro.config.settings import DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.fakes import FakeScorer, RecordingScoreSink
from mendro.detector.limits import FixedLimits
from mendro.detector.step import DetectionStep
from mendro.detector.thresholds import Thresholds


def _make_detector(
    scorer: Any = None,
    persistence_m: int = 1,
    persistence_n: int = 1,
    clear_samples: int = 1,
) -> Detector:
    settings = DetectorSettings(
        persistence_m=persistence_m,
        persistence_n=persistence_n,
        clear_samples=clear_samples,
    )
    limits = FixedLimits(
        cpu_pct=90.0,
        ram_pct=90.0,
        disk_pct=90.0,
        disk_growth_pct_per_min=1.0,
    )
    return Detector.from_settings(settings=settings, limits=limits, scorer=scorer)


class FailingScoreSink:
    """ScoreSink that raises an exception on write_detection."""

    def __init__(self, exc: Exception) -> None:
        self.exc = exc
        self.calls: list[tuple[float, float | None, int]] = []

    def write_detection(self, timestamp: float, score: float | None, level: int) -> None:
        self.calls.append((timestamp, score, level))
        raise self.exc


class TestDetectionStep:
    def test_implements_sample_exporter_protocol(self) -> None:
        detector = _make_detector()
        sink = RecordingScoreSink()
        step = DetectionStep(detector=detector, sink=sink)
        assert isinstance(step, SampleExporter)

    def test_calls_observe_then_write_detection_cold_start(self) -> None:
        detector = _make_detector()
        sink = RecordingScoreSink()
        step = DetectionStep(detector=detector, sink=sink)

        sample = make_sample(timestamp=100.0, cpu_pct=10.0)
        step.export(sample)

        assert len(sink.calls) == 1
        ts, score, level = sink.calls[0]
        assert ts == 100.0
        assert score is None
        assert level == 0  # DetectionLevel.NORMAL

    def test_calls_observe_then_write_detection_model_mode(self) -> None:
        thresholds = Thresholds(lower=0.3, upper=0.7)
        scorer = FakeScorer(thresholds=thresholds, trained_at=50.0, script=[0.85])
        detector = _make_detector(scorer=scorer)
        sink = RecordingScoreSink()
        step = DetectionStep(detector=detector, sink=sink)

        sample = make_sample(timestamp=100.0, cpu_pct=10.0)
        step.export(sample)

        assert len(sink.calls) == 1
        ts, score, level = sink.calls[0]
        assert ts == 100.0
        assert score == pytest.approx(0.85)
        assert level == 2  # DetectionLevel.UPPER as integer

    def test_failing_sink_propagates_and_detector_state_advances(self) -> None:
        # Fixed limit breach to open an incident
        detector = _make_detector(persistence_m=1, persistence_n=1)
        sink_error = RuntimeError("database disk full")
        sink = FailingScoreSink(sink_error)
        step = DetectionStep(detector=detector, sink=sink)

        breach_sample = make_sample(timestamp=100.0, cpu_pct=95.0)

        with pytest.raises(RuntimeError, match="database disk full"):
            step.export(breach_sample)

        # Sink was called
        assert len(sink.calls) == 1
        # Detector state advanced despite sink failure
        assert detector.incident_open is True

    def test_event_logging_sequence(self, caplog: pytest.LogCaptureFixture) -> None:
        # m=1, n=1 so breach immediately causes OPENED and READY_FOR_PLANNING
        detector = _make_detector(persistence_m=1, persistence_n=1, clear_samples=1)
        sink = RecordingScoreSink()
        step = DetectionStep(detector=detector, sink=sink)

        caplog.set_level(logging.INFO, logger="mendro.detector.step")

        # 1. Breach opens incident
        sample1 = make_sample(timestamp=100.0, cpu_pct=95.0)
        step.export(sample1)

        # 2. Normal sample clears incident
        sample2 = make_sample(timestamp=105.0, cpu_pct=20.0)
        step.export(sample2)

        messages = [
            record.getMessage()
            for record in caplog.records
            if record.name == "mendro.detector.step"
        ]

        # Check logged lines
        assert any("incident 1 OPENED" in msg and "100.0" in msg for msg in messages)
        assert any("incident 1 READY_FOR_PLANNING" in msg and "100.0" in msg for msg in messages)
        assert any("incident 1 CLEARED" in msg and "105.0" in msg for msg in messages)

    def test_quiet_stream_logs_nothing(self, caplog: pytest.LogCaptureFixture) -> None:
        detector = _make_detector()
        sink = RecordingScoreSink()
        step = DetectionStep(detector=detector, sink=sink)

        caplog.set_level(logging.INFO, logger="mendro.detector.step")

        for ts in (100.0, 105.0, 110.0):
            step.export(make_sample(timestamp=ts, cpu_pct=20.0))

        messages = [
            record.getMessage()
            for record in caplog.records
            if record.name == "mendro.detector.step"
        ]
        assert messages == []
