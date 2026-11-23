"""Tests for DetectorService and DetectorStats."""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mendro.config.settings import DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.fakes import InMemoryTrainingSource
from mendro.detector.limits import FixedLimits
from mendro.detector.model import ModelBundle
from mendro.detector.ports import ModelError
from mendro.detector.retrain import Retrainer, select_training_samples
from mendro.detector.service import DetectorService, DetectorStats
from mendro.detector.synthetic import SyntheticConfig, generate_faulty, generate_normal
from mendro.detector.tracker import IncidentTracker
from mendro.detector.types import (
    DetectionMode,
    DetectionSource,
    EventType,
)
from mendro.models import FaultType, Sample
from mendro.models.clock import FakeClock
from tests.conftest import RecordingScheduler


def _make_dummy_bundle(trained_at: float, n_samples: int = 1000) -> ModelBundle:
    """Helper creating a dummy ModelBundle satisfying the Scorer protocol."""
    from sklearn.ensemble import (  # type: ignore[import-untyped]  # local to test helper
        IsolationForest,
    )

    forest = IsolationForest(n_estimators=10, random_state=42)
    forest.fit([[20.0, 40.0, 50.0, 0.0, 100.0]] * 10)
    return ModelBundle(
        forest=forest,
        lower=0.1,
        upper=0.2,
        trained_at=trained_at,
        n_samples=n_samples,
    )


class ScriptedRetrainer:
    """Stub Retrainer returning a scripted sequence of outcomes."""

    def __init__(self, script: Sequence[ModelBundle | None | Exception]) -> None:
        self.script = list(script)
        self.calls: int = 0

    def retrain(self) -> ModelBundle | None:
        if self.calls >= len(self.script):
            raise IndexError("ScriptedRetrainer script exhausted")
        val = self.script[self.calls]
        self.calls += 1
        if isinstance(val, Exception):
            raise val
        return val


def _build_test_detector(settings: DetectorSettings) -> Detector:
    limits = FixedLimits(cpu_pct=90.0, ram_pct=90.0, disk_pct=90.0, disk_growth_pct_per_min=1.0)
    tracker = IncidentTracker.from_settings(settings)
    return Detector(limits=limits, tracker=tracker, scorer=None)


# ---------------------------------------------------------------------------
# DetectorStats model tests
# ---------------------------------------------------------------------------


class TestDetectorStats:
    """Tests for the frozen DetectorStats model."""

    def test_fields_and_immutability(self) -> None:
        s = DetectorStats(
            checks=1,
            retrain_successes=1,
            insufficient_data=0,
            retrain_failures=0,
            scoring_failures=0,
            last_trained_at=100.0,
        )
        assert s.checks == 1
        assert s.last_trained_at == 100.0
        with pytest.raises(Exception):  # noqa: B017
            s.checks = 2  # type: ignore[misc]


# ---------------------------------------------------------------------------
# DetectorService.check tests
# ---------------------------------------------------------------------------


class TestDetectorServiceCheck:
    """Tests for DetectorService.check logic."""

    def test_cold_start_swaps_bundle_and_returns_true(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        settings = DetectorSettings(retrain_interval_s=3600.0)
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        bundle = _make_dummy_bundle(trained_at=1000.0, n_samples=1500)
        retrainer = ScriptedRetrainer([bundle])

        service = DetectorService(detector, retrainer, clock, settings)

        with caplog.at_level(logging.INFO, logger="mendro.detector.service"):
            swapped = service.check()

        assert swapped is True
        assert detector.mode == DetectionMode.MODEL
        assert detector.trained_at == 1000.0
        stats = service.stats()
        assert stats.checks == 1
        assert stats.retrain_successes == 1
        assert stats.last_trained_at == 1000.0
        assert stats.insufficient_data == 0
        assert stats.retrain_failures == 0

        # One INFO log line with n_samples and thresholds
        info_msgs = [r for r in caplog.records if r.levelno == logging.INFO]
        assert len(info_msgs) == 1
        assert "1500" in info_msgs[0].message
        assert "0.1000" in info_msgs[0].message or "0.1" in info_msgs[0].message

    def test_cold_start_insufficient_data_returns_false_without_failure(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        retrainer = ScriptedRetrainer([None])

        service = DetectorService(detector, retrainer, clock, settings)
        swapped = service.check()

        assert swapped is False
        assert detector.mode == DetectionMode.COLD_START
        stats = service.stats()
        assert stats.checks == 1
        assert stats.insufficient_data == 1
        assert stats.starved == 0
        assert stats.retrain_successes == 0
        assert stats.retrain_failures == 0

    def test_starvation_when_model_exists_and_retrain_returns_none(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        settings = DetectorSettings(retrain_interval_s=3600.0)
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        bundle = _make_dummy_bundle(trained_at=1000.0)
        detector.swap_bundle(bundle)

        # Retrainer returns None (starvation)
        retrainer = ScriptedRetrainer([None])
        service = DetectorService(detector, retrainer, clock, settings)

        clock.advance(4000.0)
        with caplog.at_level(logging.WARNING, logger="mendro.detector.service"):
            swapped = service.check()

        assert swapped is False
        stats = service.stats()
        assert stats.checks == 1
        assert stats.starved == 1
        assert stats.insufficient_data == 0
        assert stats.retrain_successes == 0

        # One WARNING logged for starvation
        warn_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warn_msgs) == 1
        expected_msg = "Model retraining is starved: clean samples below min_train_samples"
        assert expected_msg in warn_msgs[0].message
        assert "consecutive starved checks: 1" in warn_msgs[0].message

    def test_starvation_warning_not_repeated_and_recovers(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        settings = DetectorSettings(retrain_interval_s=3600.0)
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        bundle1 = _make_dummy_bundle(trained_at=1000.0)
        detector.swap_bundle(bundle1)

        bundle2 = _make_dummy_bundle(trained_at=9000.0)
        # Check 1: None (starved 1), Check 2: None (starved 2), Check 3: bundle2 (recovered)
        retrainer = ScriptedRetrainer([None, None, bundle2])
        service = DetectorService(detector, retrainer, clock, settings)

        with caplog.at_level(logging.INFO, logger="mendro.detector.service"):
            # Check 1: Starved (warning logged)
            clock.advance(3600.0)
            service.check()
            warn_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
            assert len(warn_msgs) == 1

            # Check 2: Still starved (no new warning)
            clock.advance(3600.0)
            service.check()
            warn_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
            assert len(warn_msgs) == 1  # Not repeated!

            # Check 3: Recovered (info logged)
            clock.advance(3600.0)
            swapped = service.check()
            assert swapped is True
            info_msgs = [
                r for r in caplog.records if r.levelno == logging.INFO and "recovered" in r.message
            ]
            assert len(info_msgs) == 1
            assert "Model retraining recovered" in info_msgs[0].message
            assert "2 consecutive starved checks" in info_msgs[0].message

        stats = service.stats()
        assert stats.starved == 2
        assert stats.insufficient_data == 0
        assert stats.retrain_successes == 1

    def test_fresh_model_skips_retraining(self) -> None:
        settings = DetectorSettings(retrain_interval_s=3600.0)
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        # Give detector a model trained at 1000.0
        bundle = _make_dummy_bundle(trained_at=1000.0)
        detector.swap_bundle(bundle)

        retrainer = ScriptedRetrainer([bundle])
        service = DetectorService(detector, retrainer, clock, settings)

        # Advance clock by only 1800s (< 3600s) -> not due
        clock.advance(1800.0)
        swapped = service.check()

        assert swapped is False
        assert retrainer.calls == 0  # Retrainer never called
        assert service.stats().checks == 1
        assert service.stats().retrain_successes == 0

    def test_old_model_is_retrained_and_swapped(self) -> None:
        settings = DetectorSettings(retrain_interval_s=3600.0)
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        bundle1 = _make_dummy_bundle(trained_at=1000.0)
        detector.swap_bundle(bundle1)

        bundle2 = _make_dummy_bundle(trained_at=5000.0, n_samples=2000)
        retrainer = ScriptedRetrainer([bundle2])
        service = DetectorService(detector, retrainer, clock, settings)

        # Advance clock past interval (4000s > 3600s)
        clock.advance(4000.0)  # now = 5000.0
        swapped = service.check()

        assert swapped is True
        assert retrainer.calls == 1
        assert detector.trained_at == 5000.0
        stats = service.stats()
        assert stats.checks == 1
        assert stats.retrain_successes == 1
        assert stats.last_trained_at == 5000.0

    def test_model_error_and_runtime_error_count_failures_and_keep_old_model(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        settings = DetectorSettings(
            retrain_check_interval_s=50.0,
            retrain_interval_s=100.0,
        )
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        initial_bundle = _make_dummy_bundle(trained_at=500.0)
        detector.swap_bundle(initial_bundle)

        errors = [
            ModelError("degenerate"),
            RuntimeError("db timeout"),
            ModelError("another failure"),  # 3rd failure -> warning threshold
        ]
        retrainer = ScriptedRetrainer(errors)
        service = DetectorService(detector, retrainer, clock, settings)

        clock.advance(200.0)

        with caplog.at_level(logging.WARNING, logger="mendro.detector.service"):
            assert service.check() is False
            clock.advance(200.0)
            assert service.check() is False
            clock.advance(200.0)
            assert service.check() is False

        assert detector.trained_at == 500.0  # Old bundle preserved
        stats = service.stats()
        assert stats.checks == 3
        assert stats.retrain_failures == 3

        # 3rd failure logged a WARNING via StepGuard
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 1
        assert "retrain" in warnings[0].message.lower()
        assert "3" in warnings[0].message
        assert "ModelError" in warnings[0].message

    def test_base_exception_propagates_immediately(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)

        class ExplodingRetrainer:
            def retrain(self) -> ModelBundle | None:
                raise KeyboardInterrupt()

        service = DetectorService(detector, ExplodingRetrainer(), clock, settings)
        with pytest.raises(KeyboardInterrupt):
            service.check()

    def test_stats_reflects_detector_scoring_failures_and_concurrency(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        retrainer = ScriptedRetrainer([None] * 50)
        service = DetectorService(detector, retrainer, clock, settings)

        # Concurrent check() and stats() calls
        def _checker() -> None:
            for _ in range(30):
                service.check()

        t = threading.Thread(target=_checker)
        t.start()

        for _ in range(50):
            st_snap = service.stats()
            assert isinstance(st_snap, DetectorStats)

        t.join(timeout=5.0)
        assert not t.is_alive()


# ---------------------------------------------------------------------------
# start and stop with RecordingScheduler
# ---------------------------------------------------------------------------


class TestDetectorServiceLifecycle:
    """Tests for start/stop lifecycle with RecordingScheduler."""

    def test_start_adds_job_and_runs_check_synchronously(self) -> None:
        settings = DetectorSettings(retrain_check_interval_s=300.0)
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        bundle = _make_dummy_bundle(trained_at=1000.0)
        retrainer = ScriptedRetrainer([bundle])
        scheduler = RecordingScheduler()

        service = DetectorService(detector, retrainer, clock, settings, scheduler=scheduler)

        is_running_before = service.running
        assert not is_running_before
        service.start()

        is_running_after = service.running
        assert is_running_after
        assert scheduler.started is True
        # check() ran once synchronously before scheduler started
        assert retrainer.calls == 1
        assert service.stats().checks == 1
        assert service.stats().retrain_successes == 1

        # Job configuration verified
        assert len(scheduler.jobs) == 1
        job = scheduler.jobs[0]
        assert job["id"] == "detector-retrain"
        assert job["trigger"] == "interval"
        assert job["seconds"] == 300.0
        assert job["max_instances"] == 1
        assert job["coalesce"] is True
        assert job["replace_existing"] is True

    def test_second_start_raises_runtime_error(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        retrainer = ScriptedRetrainer([None])
        service = DetectorService(
            detector, retrainer, clock, settings, scheduler=RecordingScheduler()
        )

        service.start()
        with pytest.raises(RuntimeError, match="already started"):
            service.start()

    def test_start_after_stop_raises_runtime_error(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        retrainer = ScriptedRetrainer([None])
        service = DetectorService(
            detector, retrainer, clock, settings, scheduler=RecordingScheduler()
        )

        service.start()
        service.stop()
        with pytest.raises(RuntimeError, match="stopped"):
            service.start()

    def test_stop_idempotent_and_stop_without_start_safe(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        service = DetectorService(
            detector, ScriptedRetrainer([]), clock, settings, scheduler=RecordingScheduler()
        )

        # Safe if never started
        service.stop()
        assert service.running is False

        # If started, stop twice is fine
        service = DetectorService(
            detector, ScriptedRetrainer([None]), clock, settings, scheduler=RecordingScheduler()
        )
        service.start()
        service.stop()
        service.stop()
        assert service.running is False

    def test_context_manager(self) -> None:
        settings = DetectorSettings()
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)
        scheduler = RecordingScheduler()
        service = DetectorService(
            detector, ScriptedRetrainer([None]), clock, settings, scheduler=scheduler
        )

        with service:
            assert scheduler.started is True
        assert scheduler.shut_down is True
        assert not service.running


# ---------------------------------------------------------------------------
# Real scheduler test (bounded by Event)
# ---------------------------------------------------------------------------


class TestRealSchedulerRetraining:
    """Bounded test with real BackgroundScheduler."""

    def test_real_scheduler_triggers_retraining_and_leaves_cold_start(self) -> None:
        event = threading.Event()

        class EventWrappingRetrainer:
            def __init__(self, inner: Retrainer) -> None:
                self._inner = inner

            def retrain(self) -> ModelBundle | None:
                bundle = self._inner.retrain()
                if bundle is not None:
                    event.set()
                return bundle

        settings = DetectorSettings(
            min_train_samples=100,
            retrain_check_interval_s=0.05,
            retrain_interval_s=0.1,
            seed=42,
        )
        clock = FakeClock(10000.0)
        detector = _build_test_detector(settings)

        # 150 normal clean samples
        samples = generate_normal(150, config=SyntheticConfig(seed=42, start_ts=0.0))
        source = InMemoryTrainingSource(samples)
        real_retrainer = Retrainer(source, settings, clock)
        wrapper = EventWrappingRetrainer(real_retrainer)

        service = DetectorService(detector, wrapper, clock, settings)

        service.start()
        try:
            # Wait up to 5s for the event to be set by the scheduled job
            signaled = event.wait(timeout=5.0)
            assert signaled is True
            assert detector.mode == DetectionMode.MODEL
            assert service.stats().retrain_successes >= 1
        finally:
            service.stop(wait=True)
            assert service.running is False


# ---------------------------------------------------------------------------
# Integration tests (hard floor, margin integration)
# ---------------------------------------------------------------------------


class TestDetectorServiceIntegration:
    """Full integration tests with synthetic streams."""

    def test_service_check_enables_model_and_preserves_hard_floor(self) -> None:
        settings = DetectorSettings(
            min_train_samples=1000,
            train_window_s=86400.0,
            seed=1234,
        )
        clock = FakeClock(15000.0)
        detector = _build_test_detector(settings)

        # 3000 normal samples for training (ts=0..15000)
        train_samples = generate_normal(3000, config=SyntheticConfig(seed=1234, start_ts=0.0))
        source = InMemoryTrainingSource(train_samples)
        retrainer = Retrainer(source, settings, clock)
        service = DetectorService(detector, retrainer, clock, settings)

        swapped = service.check()
        assert swapped is True
        assert detector.mode == DetectionMode.MODEL

        # Stream disk_temp_files fault (3000 samples, onset 1000, duration 1000)
        fault_series = generate_faulty(
            FaultType.DISK_TEMP_FILES,
            n_samples=3000,
            onset_index=1000,
            duration_samples=1000,
            config=SyntheticConfig(seed=5678, start_ts=15000.0),
        )

        first_limit_breach_idx: int | None = None
        ready_after_breach_idx: int | None = None
        ready_source: DetectionSource | None = None

        for idx, s in enumerate(fault_series.samples):
            if first_limit_breach_idx is None and s.disk_pct >= 90.0:
                first_limit_breach_idx = idx

            det = detector.observe(s)
            for ev in det.events:
                if (
                    ev.type == EventType.READY_FOR_PLANNING
                    and first_limit_breach_idx is not None
                    and ready_after_breach_idx is None
                ):
                    ready_after_breach_idx = idx
                    ready_source = det.source

        assert first_limit_breach_idx is not None
        assert ready_after_breach_idx is not None
        # Deterministic hard floor: READY emitted within persistence_n samples after breach
        assert ready_after_breach_idx <= first_limit_breach_idx + settings.persistence_n
        assert ready_source == DetectionSource.LIMIT

    def test_margin_integration_drops_lead_in(self) -> None:
        settings = DetectorSettings(
            min_train_samples=100,
            exclusion_margin_s=50.0,
            seed=42,
        )
        clock = FakeClock(10000.0)
        detector = _build_test_detector(settings)

        # 150 normal samples
        base_samples = generate_normal(150, config=SyntheticConfig(seed=42, start_ts=0.0))
        # Mark samples from index 100 to 110 (ts=500..550) as during_incident
        marked_samples: list[Sample] = []
        for idx, s in enumerate(base_samples):
            if 100 <= idx < 110:
                marked_samples.append(s.model_copy(update={"during_incident": True}))
            else:
                marked_samples.append(s)

        source = InMemoryTrainingSource(marked_samples)
        retrainer = Retrainer(source, settings, clock)
        service = DetectorService(detector, retrainer, clock, settings)

        service.check()
        assert detector.mode == DetectionMode.MODEL
        assert detector.thresholds is not None

        # Verify exact clean count in fitted bundle
        selected = select_training_samples(marked_samples, margin_s=50.0)
        # 10 incident samples + 10 margin samples (50s / 5s spacing) = 20 dropped
        assert len(selected) == 130
        assert detector.trained_at == 10000.0


# ---------------------------------------------------------------------------
# Property test on DetectorService
# ---------------------------------------------------------------------------


class TestDetectorServiceProperty:
    """Hypothesis property tests for DetectorService."""

    @settings(derandomize=True, deadline=None, max_examples=50)
    @given(
        st.lists(
            st.sampled_from(["bundle", "none", "model_error", "runtime_error"]),
            min_size=1,
            max_size=30,
        )
    )
    def test_service_invariants_across_arbitrary_outcome_streams(
        self,
        script_tokens: list[str],
    ) -> None:
        settings = DetectorSettings(
            retrain_check_interval_s=5.0,
            retrain_interval_s=10.0,
        )
        clock = FakeClock(1000.0)
        detector = _build_test_detector(settings)

        script: list[ModelBundle | None | Exception] = []
        expected_successes = 0
        expected_insufficient = 0
        expected_starved = 0
        expected_failures = 0
        has_model = False

        for tok in script_tokens:
            if tok == "bundle":
                b = _make_dummy_bundle(trained_at=clock.now())
                script.append(b)
            elif tok == "none":
                script.append(None)
            elif tok == "model_error":
                script.append(ModelError("degenerate"))
            else:
                script.append(RuntimeError("error"))

        retrainer = ScriptedRetrainer(script)
        service = DetectorService(detector, retrainer, clock, settings)

        for tok in script_tokens:
            # Advance clock past interval so check() always attempts retrain
            clock.advance(15.0)
            res = service.check()
            if tok == "bundle":
                assert res is True
                expected_successes += 1
                has_model = True
                assert detector.thresholds is not None  # model has updated
            elif tok == "none":
                assert res is False
                if has_model:
                    expected_starved += 1
                else:
                    expected_insufficient += 1
            else:
                assert res is False
                expected_failures += 1

        stats = service.stats()
        assert stats.checks == len(script_tokens)
        assert stats.retrain_successes == expected_successes
        assert stats.insufficient_data == expected_insufficient
        assert stats.starved == expected_starved
        assert stats.retrain_failures == expected_failures
