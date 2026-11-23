"""Tests for Detector in backend/src/mendro/detector/detector.py."""

import threading

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mendro.collector.fakes import make_sample
from mendro.config.settings import DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.fakes import FakeScorer
from mendro.detector.limits import FixedLimits
from mendro.detector.model import fit_bundle
from mendro.detector.ports import ModelError
from mendro.detector.synthetic import SyntheticConfig, generate_faulty, generate_normal
from mendro.detector.thresholds import Thresholds
from mendro.detector.types import (
    Detection,
    DetectionLevel,
    DetectionMode,
    DetectionSource,
    EventType,
)
from mendro.models import FaultType, Sample


@pytest.fixture
def default_limits() -> FixedLimits:
    return FixedLimits(
        cpu_pct=90.0,
        ram_pct=90.0,
        disk_pct=90.0,
        disk_growth_pct_per_min=1.0,
    )


@pytest.fixture
def default_settings() -> DetectorSettings:
    return DetectorSettings(
        persistence_m=3,
        persistence_n=5,
        clear_samples=6,
        max_gap_s=15.0,
    )


@pytest.fixture
def standard_thresholds() -> Thresholds:
    return Thresholds(lower=1.0, upper=2.0)


class TestDetectorColdStart:
    def test_cold_start_initialization(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
    ) -> None:
        detector = Detector.from_settings(default_settings, default_limits)
        assert detector.mode == DetectionMode.COLD_START
        assert detector.thresholds is None
        assert detector.trained_at is None
        assert detector.scoring_failures == 0
        assert detector.incident_open is False

    def test_cold_start_observes_normal_sample(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
    ) -> None:
        detector = Detector.from_settings(default_settings, default_limits)
        sample = make_sample(timestamp=100.0, cpu_pct=25.0)
        detection = detector.observe(sample)

        assert detection.timestamp == 100.0
        assert detection.score is None
        assert detection.level == DetectionLevel.NORMAL
        assert detection.source == DetectionSource.NONE
        assert detection.mode == DetectionMode.COLD_START
        assert detection.events == ()
        assert detection.incident_open is False

    def test_cold_start_observes_limit_breaching_sample(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
    ) -> None:
        detector = Detector.from_settings(default_settings, default_limits)
        # Breaches CPU limit of 90.0
        sample = make_sample(timestamp=100.0, cpu_pct=95.0)
        detection = detector.observe(sample)

        assert detection.timestamp == 100.0
        assert detection.score is None
        assert detection.level == DetectionLevel.UPPER
        assert detection.source == DetectionSource.LIMIT
        assert detection.mode == DetectionMode.COLD_START
        assert len(detection.events) == 1
        assert detection.events[0].type == EventType.OPENED
        assert detection.incident_open is True
        assert detector.incident_open is True

    def test_incident_confirmed_lifecycle(self) -> None:
        limits = FixedLimits(
            cpu_pct=90.0,
            ram_pct=90.0,
            disk_pct=90.0,
            disk_growth_pct_per_min=1.0,
        )
        settings = DetectorSettings(
            persistence_m=2,
            persistence_n=3,
            clear_samples=2,
            max_gap_s=15.0,
        )
        detector = Detector.from_settings(settings, limits)
        assert bool(detector.incident_confirmed) is False

        # First breach: OPENED but not READY
        s1 = make_sample(timestamp=100.0, cpu_pct=95.0)
        d1 = detector.observe(s1)
        assert d1.incident_open is True
        assert bool(detector.incident_open) is True
        assert bool(detector.incident_confirmed) is False

        # Second breach: confirms incident -> READY_FOR_PLANNING
        s2 = make_sample(timestamp=105.0, cpu_pct=95.0)
        d2 = detector.observe(s2)
        assert d2.incident_open is True
        assert bool(detector.incident_confirmed) is True

        # Clear with 2 normal samples
        s3 = make_sample(timestamp=110.0, cpu_pct=10.0)
        detector.observe(s3)
        assert bool(detector.incident_confirmed) is True

        s4 = make_sample(timestamp=115.0, cpu_pct=10.0)
        d4 = detector.observe(s4)
        assert d4.incident_open is False
        assert bool(detector.incident_open) is False
        assert bool(detector.incident_confirmed) is False


class TestDetectorLevelsAndSources:
    @pytest.mark.parametrize(
        ("score", "limit_breach", "expected_level", "expected_source"),
        [
            # Limit NORMAL
            (0.5, False, DetectionLevel.NORMAL, DetectionSource.NONE),
            (1.0, False, DetectionLevel.NORMAL, DetectionSource.NONE),  # Strict threshold: <= lower
            (1.5, False, DetectionLevel.LOWER, DetectionSource.MODEL),
            (2.0, False, DetectionLevel.LOWER, DetectionSource.MODEL),  # Strict threshold: <= upper
            (2.5, False, DetectionLevel.UPPER, DetectionSource.MODEL),
            # Limit UPPER (breach)
            (0.5, True, DetectionLevel.UPPER, DetectionSource.LIMIT),
            (1.0, True, DetectionLevel.UPPER, DetectionSource.LIMIT),
            (1.5, True, DetectionLevel.UPPER, DetectionSource.LIMIT),
            (2.0, True, DetectionLevel.UPPER, DetectionSource.LIMIT),
            # Tie broken in favor of LIMIT
            (2.5, True, DetectionLevel.UPPER, DetectionSource.LIMIT),
        ],
    )
    def test_level_and_source_mapping(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
        score: float,
        limit_breach: bool,
        expected_level: DetectionLevel,
        expected_source: DetectionSource,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[score],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)
        cpu = 95.0 if limit_breach else 25.0
        sample = make_sample(timestamp=100.0, cpu_pct=cpu)

        detection = detector.observe(sample)
        assert detection.score == score
        assert detection.level == expected_level
        assert detection.source == expected_source
        assert detection.mode == DetectionMode.MODEL


class TestDetectorHardFloor:
    def test_falling_disk_never_breaches_limits(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[0.5],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)
        sample = make_sample(timestamp=100.0, disk_growth_pct_per_min=-10.0)
        detection = detector.observe(sample)
        assert detection.level == DetectionLevel.NORMAL
        assert detection.source == DetectionSource.NONE

    def test_fixed_limit_breach_forces_upper_with_low_model_score(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[0.1],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)
        sample = make_sample(timestamp=100.0, ram_pct=95.0)  # ram limit is 90.0
        detection = detector.observe(sample)
        assert detection.level == DetectionLevel.UPPER
        assert detection.source == DetectionSource.LIMIT


class TestDetectorEventsAndState:
    def test_upper_samples_emit_opened_and_ready(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        # 3 UPPER samples should trigger OPENED on sample 0, READY_FOR_PLANNING on sample 2
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[2.5, 2.5, 2.5],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        d0 = detector.observe(make_sample(timestamp=100.0))
        assert len(d0.events) == 1
        assert d0.events[0].type == EventType.OPENED
        assert d0.incident_open is True

        d1 = detector.observe(make_sample(timestamp=105.0))
        assert len(d1.events) == 0
        assert d1.incident_open is True

        d2 = detector.observe(make_sample(timestamp=110.0))
        assert len(d2.events) == 1
        assert d2.events[0].type == EventType.READY_FOR_PLANNING
        assert d2.incident_open is True

    def test_detector_ignores_during_incident_flag_on_sample(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[0.5, 0.5],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        # Flag is True, but sample is normal -> detector stays IDLE
        d0 = detector.observe(make_sample(timestamp=100.0, during_incident=True))
        assert d0.level == DetectionLevel.NORMAL
        assert d0.incident_open is False

        # Flag is False, but sample is normal -> detector stays IDLE
        d1 = detector.observe(make_sample(timestamp=105.0, during_incident=False))
        assert d1.level == DetectionLevel.NORMAL
        assert d1.incident_open is False


class TestDetectorSwapBundle:
    def test_swap_bundle_transitions_mode_and_updates_properties(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        detector = Detector.from_settings(default_settings, default_limits)

        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=2000.0,
            script=[1.5],
        )
        detector.swap_bundle(scorer)

        assert detector.mode == DetectionMode.MODEL
        assert detector.thresholds == standard_thresholds
        assert detector.trained_at == 2000.0

        d = detector.observe(make_sample(timestamp=100.0))
        assert d.mode == DetectionMode.MODEL
        assert d.score == 1.5
        assert d.level == DetectionLevel.LOWER
        assert d.source == DetectionSource.MODEL


class TestDetectorDegradedScoring:
    def test_model_error_falls_back_to_cold_start_and_increments_counter(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[ModelError("inference failed"), 0.5],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        # First sample encounters ModelError
        d0 = detector.observe(make_sample(timestamp=100.0, cpu_pct=25.0))
        assert d0.score is None
        assert d0.mode == DetectionMode.COLD_START
        assert d0.level == DetectionLevel.NORMAL
        assert d0.source == DetectionSource.NONE
        assert detector.scoring_failures == 1

        # Second sample succeeds
        d1 = detector.observe(make_sample(timestamp=105.0, cpu_pct=25.0))
        assert d1.score == 0.5
        assert d1.mode == DetectionMode.MODEL
        assert d1.level == DetectionLevel.NORMAL
        assert d1.source == DetectionSource.NONE
        assert detector.scoring_failures == 1

    def test_model_error_with_fixed_limit_breach_still_applies_limits(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[ModelError("crash")],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        # Sample breaches fixed limit
        d = detector.observe(make_sample(timestamp=100.0, cpu_pct=95.0))
        assert d.score is None
        assert d.mode == DetectionMode.COLD_START
        assert d.level == DetectionLevel.UPPER
        assert d.source == DetectionSource.LIMIT
        assert detector.scoring_failures == 1
        assert detector.incident_open is True

    def test_non_model_error_propagates(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        class NonModelErrorScorer(FakeScorer):
            def score_sample(self, sample: Sample) -> float:
                raise RuntimeError("unexpected system failure")

        scorer = NonModelErrorScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        with pytest.raises(RuntimeError, match="unexpected system failure"):
            detector.observe(make_sample(timestamp=100.0))
        assert detector.scoring_failures == 0


class TestDetectorD13LlmRunning:
    def test_llm_running_is_scored_but_bypasses_tracker(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[2.5, 2.5],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        # Sample with llm_running=True and score 2.5 (anomalous)
        sample0 = make_sample(timestamp=100.0, llm_running=True)
        d0 = detector.observe(sample0)

        assert d0.score == 2.5
        assert d0.mode == DetectionMode.MODEL
        assert d0.level == DetectionLevel.NORMAL
        assert d0.source == DetectionSource.NONE
        assert d0.events == ()
        assert d0.incident_open is False
        assert detector.incident_open is False

        # Next sample has llm_running=False; opens incident
        sample1 = make_sample(timestamp=105.0, llm_running=False)
        d1 = detector.observe(sample1)

        assert d1.score == 2.5
        assert d1.level == DetectionLevel.UPPER
        assert d1.source == DetectionSource.MODEL
        assert len(d1.events) == 1
        assert d1.events[0].type == EventType.OPENED
        assert d1.incident_open is True

    def test_llm_running_while_incident_open_preserves_open_state(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=[2.5, 0.5, 0.5],
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer)

        # Open incident
        detector.observe(make_sample(timestamp=100.0))
        assert detector.incident_open is True

        # Observe with llm_running=True
        d_llm = detector.observe(make_sample(timestamp=105.0, llm_running=True))
        assert d_llm.score == 0.5
        assert d_llm.level == DetectionLevel.NORMAL
        assert d_llm.source == DetectionSource.NONE
        assert d_llm.events == ()
        assert d_llm.incident_open is True
        assert detector.incident_open is True


class TestDetectorThreadSafety:
    def test_concurrent_observe_and_swap_bundle(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scorer1 = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=1000.0,
            script=lambda s: 0.5,
        )
        scorer2 = FakeScorer(
            thresholds=standard_thresholds,
            trained_at=2000.0,
            script=lambda s: 1.5,
        )
        detector = Detector.from_settings(default_settings, default_limits, scorer=scorer1)

        stop_event = threading.Event()
        errors: list[Exception] = []

        def worker_observe() -> None:
            ts = 1000.0
            try:
                while not stop_event.is_set():
                    detector.observe(make_sample(timestamp=ts))
                    ts += 5.0
            except Exception as e:
                errors.append(e)

        def worker_mutate() -> None:
            try:
                for i in range(100):
                    scorer = scorer2 if i % 2 == 0 else scorer1
                    detector.swap_bundle(scorer)
                    _ = detector.mode
                    _ = detector.incident_open
                    _ = detector.incident_confirmed
                    _ = detector.thresholds
                    _ = detector.trained_at
                    _ = detector.scoring_failures
            except Exception as e:
                errors.append(e)

        t1 = threading.Thread(target=worker_observe)
        t2 = threading.Thread(target=worker_mutate)

        t1.start()
        t2.start()
        t2.join()
        stop_event.set()
        t1.join()

        assert not errors


class TestDetectorDeterminism:
    def test_identical_input_produces_identical_detections(
        self,
        default_limits: FixedLimits,
        default_settings: DetectorSettings,
        standard_thresholds: Thresholds,
    ) -> None:
        scores = [0.5, 1.5, 2.5, 2.5, 2.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
        samples = [make_sample(timestamp=100.0 + i * 5.0) for i in range(len(scores))]

        det1 = Detector.from_settings(
            default_settings,
            default_limits,
            scorer=FakeScorer(standard_thresholds, 1000.0, scores),
        )
        det2 = Detector.from_settings(
            default_settings,
            default_limits,
            scorer=FakeScorer(standard_thresholds, 1000.0, scores),
        )

        res1 = [det1.observe(s) for s in samples]
        res2 = [det2.observe(s) for s in samples]

        assert res1 == res2


class TestDetectorHypothesis:
    @given(
        scores=st.lists(
            st.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False),
            min_size=1,
            max_size=30,
        ),
        llm_flags=st.lists(st.booleans(), min_size=30, max_size=30),
    )
    def test_hypothesis_invariants(
        self,
        scores: list[float],
        llm_flags: list[bool],
    ) -> None:
        limits = FixedLimits(
            cpu_pct=90.0,
            ram_pct=90.0,
            disk_pct=90.0,
            disk_growth_pct_per_min=1.0,
        )
        settings = DetectorSettings(
            persistence_m=3,
            persistence_n=5,
            clear_samples=6,
            max_gap_s=15.0,
        )
        thresholds = Thresholds(lower=1.0, upper=2.0)
        scorer = FakeScorer(thresholds, 1000.0, scores)
        detector = Detector.from_settings(settings, limits, scorer=scorer)

        ts = 1000.0
        for _score, llm_running in zip(scores, llm_flags[: len(scores)], strict=True):
            sample = make_sample(timestamp=ts, llm_running=llm_running)
            detection = detector.observe(sample)
            # Detection validator ran and succeeded
            assert isinstance(detection, Detection)
            assert detection.timestamp == ts
            ts += 5.0


class TestDetectorRealModelIntegration:
    def test_real_model_on_fault_shapes(
        self,
        default_limits: FixedLimits,
    ) -> None:
        settings = DetectorSettings(seed=1234)
        config = SyntheticConfig(seed=1234)
        # Fit bundle on 5000 normal samples
        train_samples = generate_normal(5000, config=config)
        bundle = fit_bundle(train_samples, settings, trained_at=1_700_000_000.0)

        # Test disk_temp_files fault (onset 1000, duration 1000 in 3000-sample run)
        series_disk = generate_faulty(
            fault_type=FaultType.DISK_TEMP_FILES,
            n_samples=3000,
            onset_index=1000,
            duration_samples=1000,
            config=config,
        )
        detector_disk = Detector.from_settings(settings, default_limits, scorer=bundle)
        emitted_events_disk: list[tuple[int, EventType]] = []
        for idx, sample in enumerate(series_disk.samples):
            det = detector_disk.observe(sample)
            for ev in det.events:
                emitted_events_disk.append((idx, ev.type))

        # Check READY was emitted for disk_temp_files
        ready_events_disk = [
            idx for idx, ev in emitted_events_disk if ev == EventType.READY_FOR_PLANNING
        ]
        assert len(ready_events_disk) >= 1
        assert ready_events_disk[0] >= 1000
        # Incident should be closed 200 samples after fault window ends (sample 2200)
        # Evaluate up to sample 2200 and check that detector is idle
        assert not detector_disk.incident_open

        # Test memory_leak fault (onset 1000, duration 1000 in 3000-sample run)
        series_mem = generate_faulty(
            fault_type=FaultType.MEMORY_LEAK,
            n_samples=3000,
            onset_index=1000,
            duration_samples=1000,
            config=config,
        )
        detector_mem = Detector.from_settings(settings, default_limits, scorer=bundle)
        emitted_events_mem: list[tuple[int, EventType]] = []
        for idx, sample in enumerate(series_mem.samples):
            det = detector_mem.observe(sample)
            for ev in det.events:
                emitted_events_mem.append((idx, ev.type))

        # Check READY was emitted for memory_leak
        ready_events_mem = [
            idx for idx, ev in emitted_events_mem if ev == EventType.READY_FOR_PLANNING
        ]
        assert len(ready_events_mem) >= 1
        assert ready_events_mem[0] >= 1000
        # Incident should be closed 200 samples after fault window ends (sample 2200)
        assert not detector_mem.incident_open
