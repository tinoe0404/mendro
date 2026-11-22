"""Tests for IsolationForest model bundle, fitting, and scoring in mendro.detector.model."""

import math
import threading
import time

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.model import (
    ModelBundle,
    fit_bundle,
    sample_to_level,
    score_sample,
    score_samples,
    score_to_level,
)
from mendro.detector.synthetic import SyntheticConfig, generate_faulty, generate_normal
from mendro.detector.types import DetectionLevel, DetectionSource
from mendro.models import FaultType, Sample
from mendro.models.clock import FakeClock


@pytest.fixture
def default_settings() -> DetectorSettings:
    return DetectorSettings(n_estimators=50, min_train_samples=200, seed=42)


@pytest.fixture
def normal_samples() -> list[Sample]:
    return generate_normal(300, SyntheticConfig(seed=123))


@pytest.fixture
def trained_bundle(normal_samples: list[Sample], default_settings: DetectorSettings) -> ModelBundle:
    return fit_bundle(normal_samples, default_settings, trained_at=1_700_000_000.0)


@pytest.fixture
def default_limits() -> FixedLimits:
    return FixedLimits(
        cpu_pct=90.0,
        ram_pct=90.0,
        disk_pct=90.0,
        disk_growth_pct_per_min=2.0,
    )


class TestModelBundleValidation:
    def test_bundle_is_frozen(self, trained_bundle: ModelBundle) -> None:
        with pytest.raises(ValidationError):
            trained_bundle.lower = 0.5  # type: ignore[misc]

    def test_bundle_attributes(self, trained_bundle: ModelBundle) -> None:
        assert trained_bundle.forest is not None
        assert math.isfinite(trained_bundle.lower)
        assert math.isfinite(trained_bundle.upper)
        assert trained_bundle.upper > trained_bundle.lower
        assert trained_bundle.trained_at == 1_700_000_000.0
        assert trained_bundle.n_samples == 300

    def test_bundle_thresholds_property(self, trained_bundle: ModelBundle) -> None:
        thresholds = trained_bundle.thresholds
        assert thresholds.lower == trained_bundle.lower
        assert thresholds.upper == trained_bundle.upper

    def test_rejects_none_forest(self) -> None:
        with pytest.raises(ValidationError, match="forest must not be None"):
            ModelBundle(
                forest=None,
                lower=0.1,
                upper=0.2,
                trained_at=100.0,
                n_samples=200,
            )

    @pytest.mark.parametrize(
        ("lower", "upper"),
        [
            (0.2, 0.1),
            (0.2, 0.2),
            (float("nan"), 0.5),
            (0.1, float("inf")),
        ],
    )
    def test_rejects_invalid_thresholds(self, lower: float, upper: float) -> None:
        with pytest.raises(ValidationError):
            ModelBundle(
                forest="dummy_forest",
                lower=lower,
                upper=upper,
                trained_at=100.0,
                n_samples=200,
            )

    def test_rejects_non_finite_trained_at(self) -> None:
        with pytest.raises(ValidationError, match="trained_at must be a finite timestamp"):
            ModelBundle(
                forest="dummy_forest",
                lower=0.1,
                upper=0.2,
                trained_at=float("nan"),
                n_samples=200,
            )

    def test_rejects_n_samples_less_than_one(self) -> None:
        with pytest.raises(ValidationError, match="n_samples must be at least 1"):
            ModelBundle(
                forest="dummy_forest",
                lower=0.1,
                upper=0.2,
                trained_at=100.0,
                n_samples=0,
            )


class TestFitBundle:
    def test_fit_bundle_success(
        self, normal_samples: list[Sample], default_settings: DetectorSettings
    ) -> None:
        bundle = fit_bundle(normal_samples, default_settings, trained_at=1000.0)
        assert isinstance(bundle, ModelBundle)
        assert bundle.n_samples == len(normal_samples)
        assert bundle.trained_at == 1000.0
        assert bundle.upper > bundle.lower

    def test_fit_bundle_uses_clock(
        self, normal_samples: list[Sample], default_settings: DetectorSettings
    ) -> None:
        clock = FakeClock(start_time=12345.0)
        bundle = fit_bundle(normal_samples, default_settings, clock=clock)
        assert bundle.trained_at == 12345.0

    def test_fit_bundle_determinism(
        self, normal_samples: list[Sample], default_settings: DetectorSettings
    ) -> None:
        bundle1 = fit_bundle(normal_samples, default_settings)
        bundle2 = fit_bundle(normal_samples, default_settings)

        assert bundle1.lower == bundle2.lower
        assert bundle1.upper == bundle2.upper

        test_sample = normal_samples[0]
        score1 = score_sample(bundle1, test_sample)
        score2 = score_sample(bundle2, test_sample)
        assert score1 == score2

    def test_fit_bundle_different_seed_different_results(
        self, normal_samples: list[Sample]
    ) -> None:
        s1 = DetectorSettings(n_estimators=50, min_train_samples=200, seed=42)
        s2 = DetectorSettings(n_estimators=50, min_train_samples=200, seed=999)

        b1 = fit_bundle(normal_samples, s1)
        b2 = fit_bundle(normal_samples, s2)

        test_sample = normal_samples[0]
        score1 = score_sample(b1, test_sample)
        score2 = score_sample(b2, test_sample)
        assert (b1.lower, b1.upper, score1) != (b2.lower, b2.upper, score2)

    def test_fit_bundle_rejects_insufficient_samples(
        self, normal_samples: list[Sample], default_settings: DetectorSettings
    ) -> None:
        short_samples = normal_samples[:100]  # default_settings.min_train_samples is 200
        with pytest.raises(ValueError, match="Insufficient training samples"):
            fit_bundle(short_samples, default_settings)

    def test_fit_bundle_rejects_constant_features(self, default_settings: DetectorSettings) -> None:
        # Create 250 identical samples
        constant_sample = Sample(
            timestamp=100.0,
            cpu_pct=25.0,
            ram_pct=50.0,
            disk_pct=60.0,
            disk_growth_pct_per_min=0.0,
            net_kbps=100.0,
            during_incident=False,
            llm_running=False,
        )
        constant_samples = [constant_sample] * 250
        with pytest.raises(ValueError, match="constant-feature dataset"):
            fit_bundle(constant_samples, default_settings)


class TestScoring:
    def test_score_sample_returns_finite_float(
        self, trained_bundle: ModelBundle, normal_samples: list[Sample]
    ) -> None:
        score = score_sample(trained_bundle, normal_samples[0])
        assert isinstance(score, float)
        assert math.isfinite(score)

    def test_score_samples_vectorised(
        self, trained_bundle: ModelBundle, normal_samples: list[Sample]
    ) -> None:
        empty_scores = score_samples(trained_bundle, [])
        assert isinstance(empty_scores, np.ndarray)
        assert len(empty_scores) == 0

        scores = score_samples(trained_bundle, normal_samples)
        assert isinstance(scores, np.ndarray)
        assert scores.shape == (len(normal_samples),)
        for i, s in enumerate(normal_samples):
            assert scores[i] == pytest.approx(score_sample(trained_bundle, s), abs=1e-6)

    def test_fault_samples_score_higher_than_normal_median(
        self, trained_bundle: ModelBundle
    ) -> None:
        # Held-out normal samples
        held_out_normal = generate_normal(500, SyntheticConfig(seed=777))
        normal_scores = score_samples(trained_bundle, held_out_normal)
        median_normal_score = float(np.median(normal_scores))

        # Test each of the five real fault shapes
        for fault_type in (
            FaultType.DISK_TEMP_FILES,
            FaultType.DISK_LOGS,
            FaultType.MEMORY_LEAK,
            FaultType.SERVICE_DOWN,
            FaultType.CONFIG_ERROR,
        ):
            fault_series = generate_faulty(
                fault_type=fault_type,
                n_samples=500,
                onset_index=100,
                duration_samples=300,
                config=SyntheticConfig(seed=888),
            )
            # Evaluate samples well inside the fault episode
            fault_samples = fault_series.samples[150:400]
            fault_scores = score_samples(trained_bundle, fault_samples)
            median_fault_score = float(np.median(fault_scores))

            # The fault episode must score higher than the held-out normal median
            assert median_fault_score > median_normal_score, (
                f"Fault {fault_type} failed to score higher than normal median"
            )


class TestLevelFunctions:
    def test_score_to_level_boundaries(self) -> None:
        lower = 0.1
        upper = 0.5

        assert score_to_level(0.0, lower, upper) == DetectionLevel.NORMAL
        assert score_to_level(0.1, lower, upper) == DetectionLevel.NORMAL  # strict > lower
        assert score_to_level(0.1001, lower, upper) == DetectionLevel.LOWER
        assert score_to_level(0.3, lower, upper) == DetectionLevel.LOWER
        assert score_to_level(0.5, lower, upper) == DetectionLevel.LOWER  # strict > upper
        assert score_to_level(0.5001, lower, upper) == DetectionLevel.UPPER
        assert score_to_level(1.0, lower, upper) == DetectionLevel.UPPER

    def test_sample_to_level_pure_model(
        self, trained_bundle: ModelBundle, default_limits: FixedLimits
    ) -> None:
        normal_sample = Sample(
            timestamp=100.0,
            cpu_pct=25.0,
            ram_pct=48.0,
            disk_pct=55.0,
            disk_growth_pct_per_min=0.01,
            net_kbps=150.0,
            during_incident=False,
            llm_running=False,
        )
        assert default_limits.level(normal_sample) == DetectionLevel.NORMAL

        # When score is <= lower -> NORMAL, NONE
        level, source = sample_to_level(
            trained_bundle, normal_sample, default_limits, score=trained_bundle.lower - 0.1
        )
        assert level == DetectionLevel.NORMAL
        assert source == DetectionSource.NONE

        # When score is in (lower, upper] -> LOWER, MODEL
        mid_score = (trained_bundle.lower + trained_bundle.upper) / 2.0
        level, source = sample_to_level(
            trained_bundle, normal_sample, default_limits, score=mid_score
        )
        assert level == DetectionLevel.LOWER
        assert source == DetectionSource.MODEL

        # When score is > upper -> UPPER, MODEL
        level, source = sample_to_level(
            trained_bundle, normal_sample, default_limits, score=trained_bundle.upper + 0.1
        )
        assert level == DetectionLevel.UPPER
        assert source == DetectionSource.MODEL

    def test_sample_to_level_hard_floor_limit_breaches(
        self, trained_bundle: ModelBundle, default_limits: FixedLimits
    ) -> None:
        # Sample with CPU breaching fixed limit (95% >= 90%)
        breached_sample = Sample(
            timestamp=100.0,
            cpu_pct=95.0,
            ram_pct=48.0,
            disk_pct=55.0,
            disk_growth_pct_per_min=0.01,
            net_kbps=150.0,
            during_incident=False,
            llm_running=False,
        )
        assert default_limits.level(breached_sample) == DetectionLevel.UPPER

        # Model is NORMAL, limit is UPPER -> level UPPER, source LIMIT
        level, source = sample_to_level(
            trained_bundle, breached_sample, default_limits, score=trained_bundle.lower - 0.1
        )
        assert level == DetectionLevel.UPPER
        assert source == DetectionSource.LIMIT

        # Model is LOWER, limit is UPPER -> level UPPER, source LIMIT
        mid_score = (trained_bundle.lower + trained_bundle.upper) / 2.0
        level, source = sample_to_level(
            trained_bundle, breached_sample, default_limits, score=mid_score
        )
        assert level == DetectionLevel.UPPER
        assert source == DetectionSource.LIMIT

        # Model is UPPER, limit is UPPER -> level UPPER, source LIMIT (LIMIT wins ties!)
        level, source = sample_to_level(
            trained_bundle, breached_sample, default_limits, score=trained_bundle.upper + 0.1
        )
        assert level == DetectionLevel.UPPER
        assert source == DetectionSource.LIMIT

    def test_bundle_methods_match_standalone_functions(
        self, trained_bundle: ModelBundle, default_limits: FixedLimits
    ) -> None:
        sample = Sample(
            timestamp=100.0,
            cpu_pct=25.0,
            ram_pct=48.0,
            disk_pct=55.0,
            disk_growth_pct_per_min=0.01,
            net_kbps=150.0,
            during_incident=False,
            llm_running=False,
        )
        # score_sample method vs function
        s1 = trained_bundle.score_sample(sample)
        s2 = score_sample(trained_bundle, sample)
        assert s1 == s2

        # sample_to_level method vs function
        l1, src1 = trained_bundle.sample_to_level(sample, default_limits)
        l2, src2 = sample_to_level(trained_bundle, sample, default_limits)
        assert (l1, src1) == (l2, src2)


class TestThreadSafeBundleSwap:
    def test_concurrent_bundle_swaps(
        self, normal_samples: list[Sample], default_limits: FixedLimits
    ) -> None:
        """Verify that swapping a bundle reference concurrently never exposes torn state."""
        s1 = DetectorSettings(n_estimators=30, min_train_samples=200, seed=42)
        s2 = DetectorSettings(n_estimators=30, min_train_samples=200, seed=99)

        bundle1 = fit_bundle(normal_samples, s1)
        bundle2 = fit_bundle(normal_samples, s2)

        class Holder:
            def __init__(self, initial: ModelBundle) -> None:
                self._lock = threading.Lock()
                self._bundle = initial

            def get(self) -> ModelBundle:
                with self._lock:
                    return self._bundle

            def swap(self, new_bundle: ModelBundle) -> None:
                with self._lock:
                    self._bundle = new_bundle

        holder = Holder(bundle1)
        errors: list[str] = []
        stop_event = threading.Event()
        sample = normal_samples[0]

        def reader_worker() -> None:
            while not stop_event.is_set():
                b = holder.get()
                if b.upper <= b.lower:
                    errors.append(f"Inconsistent thresholds: {b.lower} >= {b.upper}")
                score = b.score_sample(sample)
                if not math.isfinite(score):
                    errors.append(f"Non-finite score: {score}")
                level, _ = b.sample_to_level(sample, default_limits, score=score)
                _ = level.value

        def writer_worker() -> None:
            for _ in range(50):
                holder.swap(bundle2)
                time.sleep(0.001)
                holder.swap(bundle1)
                time.sleep(0.001)

        readers = [threading.Thread(target=reader_worker) for _ in range(4)]
        writer = threading.Thread(target=writer_worker)

        for r in readers:
            r.start()
        writer.start()

        writer.join()
        stop_event.set()
        for r in readers:
            r.join()

        assert not errors, f"Concurrent bundle access saw errors: {errors}"


class TestModelProperty:
    @settings(derandomize=True, deadline=None)
    @given(
        score=st.floats(min_value=-10.0, max_value=10.0),
        lower=st.floats(min_value=-5.0, max_value=0.0),
        gap=st.floats(min_value=0.1, max_value=5.0),
    )
    def test_property_score_to_level_monotonicity(
        self, score: float, lower: float, gap: float
    ) -> None:
        upper = lower + gap
        lvl = score_to_level(score, lower, upper)
        if score <= lower:
            assert lvl == DetectionLevel.NORMAL
        elif score <= upper:
            assert lvl == DetectionLevel.LOWER
        else:
            assert lvl == DetectionLevel.UPPER
