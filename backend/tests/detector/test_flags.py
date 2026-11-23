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
        limits = FixedLimits(
            cpu_pct=90.0,
            ram_pct=90.0,
            disk_pct=90.0,
            disk_growth_pct_per_min=1.0,
        )
        settings = DetectorSettings(
            persistence_m=2,
            persistence_n=3,
            clear_samples=3,
            max_gap_s=15.0,
        )
        detector = Detector.from_settings(settings, limits)
        flags = DetectorFlags(detector)

        assert not flags.during_incident()
        assert not flags.llm_running()

        from mendro.collector.fakes import make_sample

        # Sample 1: first breach opens incident, but not yet confirmed (ready is False)
        det1 = detector.observe(make_sample(timestamp=100.0, cpu_pct=95.0))
        assert det1.level == DetectionLevel.UPPER
        assert bool(detector.incident_open) is True
        assert bool(detector.incident_confirmed) is False
        assert bool(flags.during_incident()) is False

        # Sample 2: second breach confirms incident (ready is True)
        det2 = detector.observe(make_sample(timestamp=105.0, cpu_pct=95.0))
        assert det2.level == DetectionLevel.UPPER
        assert bool(detector.incident_open) is True
        assert bool(detector.incident_confirmed) is True
        assert bool(flags.during_incident()) is True

        # Clear with 3 normal samples
        for t in (110.0, 115.0, 120.0):
            detector.observe(make_sample(timestamp=t, cpu_pct=10.0))

        assert bool(detector.incident_open) is False
        assert bool(detector.incident_confirmed) is False
        assert bool(flags.during_incident()) is False

    def test_flag_timing_integration_with_collector(self) -> None:
        limits = FixedLimits(
            cpu_pct=90.0,
            ram_pct=90.0,
            disk_pct=90.0,
            disk_growth_pct_per_min=1.0,
        )
        settings = DetectorSettings(
            persistence_m=2,
            persistence_n=3,
            clear_samples=3,
            max_gap_s=15.0,
        )
        detector = Detector.from_settings(settings, limits)
        flags = DetectorFlags(detector)

        # Scripted readings: warmup, then:
        # sample 1 (cpu 95): triggers UPPER limit -> OPENED (not ready yet)
        # sample 2 (cpu 95): triggers UPPER limit -> READY_FOR_PLANNING
        # sample 3 (cpu 20): normal (clear 1 of 3)
        # sample 4 (cpu 20): normal (clear 2 of 3)
        # sample 5 (cpu 20): normal (clear 3 of 3) -> CLEARED
        # sample 6 (cpu 20): normal (post-cleared)
        readings = [
            make_reading(cpu_pct=10.0),  # warmup
            make_reading(cpu_pct=95.0),  # sample 1
            make_reading(cpu_pct=95.0),  # sample 2
            make_reading(cpu_pct=20.0),  # sample 3
            make_reading(cpu_pct=20.0),  # sample 4
            make_reading(cpu_pct=20.0),  # sample 5
            make_reading(cpu_pct=20.0),  # sample 6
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
        assert bool(detector.incident_open) is True
        assert bool(detector.incident_confirmed) is False

        clock.advance(5.0)

        # Sample 2: collected while OPEN but before READY -> during_incident is False
        s2 = collector.collect()
        assert not s2.during_incident
        d2 = detector.observe(s2)
        assert d2.level == DetectionLevel.UPPER
        assert bool(detector.incident_open) is True
        assert bool(detector.incident_confirmed) is True

        clock.advance(5.0)

        # Sample 3: collected AFTER READY event -> during_incident is True
        s3 = collector.collect()
        assert bool(s3.during_incident) is True
        _ = detector.observe(s3)
        assert bool(detector.incident_open) is True
        assert bool(detector.incident_confirmed) is True

        clock.advance(5.0)

        # Sample 4: clear 2 of 3 -> still during_incident
        s4 = collector.collect()
        assert bool(s4.during_incident) is True
        _ = detector.observe(s4)
        assert bool(detector.incident_confirmed) is True

        clock.advance(5.0)

        # Sample 5: clear 3 of 3 -> CLEARED emitted
        s5 = collector.collect()
        assert bool(s5.during_incident) is True
        d5 = detector.observe(s5)
        assert any(e.type.name == "CLEARED" for e in d5.events)
        assert bool(detector.incident_open) is False
        assert bool(detector.incident_confirmed) is False

        clock.advance(5.0)

        # Sample 6: collected AFTER CLEARED -> during_incident is False again
        s6 = collector.collect()
        assert not s6.during_incident
