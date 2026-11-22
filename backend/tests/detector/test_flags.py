"""Tests for DetectorFlags in backend/src/mendro/detector/flags.py."""

from mendro.collector.collector import Collector
from mendro.collector.fakes import FakeReader, make_reading
from mendro.collector.ports import FlagProvider
from mendro.config.settings import CollectorSettings, DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.flags import DetectorFlags
from mendro.detector.limits import FixedLimits
from mendro.detector.types import DetectionLevel
from mendro.models.clock import FakeClock


def _make_detector() -> Detector:
    limits = FixedLimits(
        cpu_pct=90.0,
        ram_pct=90.0,
        disk_pct=90.0,
        disk_growth_pct_per_min=1.0,
    )
    settings = DetectorSettings(
        persistence_m=1,
        persistence_n=3,
        clear_samples=3,
        max_gap_s=15.0,
    )
    return Detector.from_settings(settings, limits)


class TestDetectorFlags:
    def test_detector_flags_satisfies_flag_provider_protocol(self) -> None:
        detector = _make_detector()
        flags = DetectorFlags(detector)
        assert isinstance(flags, FlagProvider)

    def test_detector_flags_reflects_detector_incident_state(self) -> None:
        detector = _make_detector()
        flags = DetectorFlags(detector)

        assert not flags.during_incident()
        assert not flags.llm_running()

        # Simulate sample opening incident via limits
        from mendro.collector.fakes import make_sample

        det = detector.observe(make_sample(timestamp=100.0, cpu_pct=95.0))
        assert det.level == DetectionLevel.UPPER
        assert detector.incident_open
        assert flags.during_incident()

    def test_flag_timing_integration_with_collector(self) -> None:
        detector = _make_detector()
        flags = DetectorFlags(detector)

        # Scripted readings: warmup, then sample 1 (high cpu > 90), sample 2, sample 3
        readings = [
            make_reading(cpu_pct=10.0),  # warmup
            make_reading(cpu_pct=95.0),  # sample 1: triggers UPPER limit
            make_reading(cpu_pct=20.0),  # sample 2: normal
            make_reading(cpu_pct=20.0),  # sample 3: normal
        ]
        reader = FakeReader(readings)
        clock = FakeClock(start_time=100.0)
        collector = Collector.from_settings(
            CollectorSettings(),
            reader=reader,
            clock=clock,
            flags=flags,
        )
        collector.warm_up()

        # Sample 1: collected before incident is open
        s1 = collector.collect()
        assert not s1.during_incident
        d1 = detector.observe(s1)
        assert d1.level == DetectionLevel.UPPER
        assert detector.incident_open

        clock.advance(5.0)

        # Sample 2: collected after sample 1 opened incident
        s2 = collector.collect()
        assert s2.during_incident
        _ = detector.observe(s2)
        assert detector.incident_open

        clock.advance(5.0)

        # Sample 3: collected while incident remains open
        s3 = collector.collect()
        assert s3.during_incident
        _ = detector.observe(s3)
        assert detector.incident_open
