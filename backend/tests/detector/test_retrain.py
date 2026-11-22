"""Tests for select_training_samples and Retrainer."""

from __future__ import annotations

import math
from collections.abc import Sequence

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mendro.collector.fakes import make_reading
from mendro.config.settings import DetectorSettings
from mendro.detector.fakes import InMemoryTrainingSource
from mendro.detector.model import ModelBundle
from mendro.detector.ports import ModelError
from mendro.detector.retrain import Retrainer, select_training_samples
from mendro.detector.synthetic import SyntheticConfig, generate_normal
from mendro.models import Sample
from mendro.models.clock import FakeClock


def _make_sample(
    timestamp: float,
    *,
    during_incident: bool = False,
    llm_running: bool = False,
    cpu: float = 20.0,
    ram: float = 40.0,
    disk: float = 50.0,
    growth: float = 0.0,
    net: float = 100.0,
) -> Sample:
    """Helper creating a test sample with specified timestamp and flags."""
    return Sample(
        timestamp=timestamp,
        cpu_pct=cpu,
        ram_pct=ram,
        disk_pct=disk,
        disk_growth_pct_per_min=growth,
        net_kbps=net,
        during_incident=during_incident,
        llm_running=llm_running,
    )


# ---------------------------------------------------------------------------
# Naive quadratic reference oracle for differential property testing
# ---------------------------------------------------------------------------


def naive_select_oracle(samples: Sequence[Sample], margin_s: float) -> list[Sample]:
    """Quadratic reference oracle for select_training_samples.

    Finds all runs of during_incident == True, identifies their start timestamps,
    and checks every sample against all exclusion windows.
    """
    if not samples:
        return []

    # Identify all run starts
    run_starts: list[float] = []
    in_run = False
    for s in samples:
        if s.during_incident:
            if not in_run:
                run_starts.append(s.timestamp)
                in_run = True
        else:
            in_run = False

    result: list[Sample] = []
    for s in samples:
        # Rule (a): drop flagged
        if s.during_incident or s.llm_running:
            continue
        # Rule (b): drop if in [run_start - margin_s, run_start) for ANY run
        in_margin = False
        for r_start in run_starts:
            if r_start - margin_s <= s.timestamp < r_start:
                in_margin = True
                break
        if not in_margin:
            result.append(s)
    return result


# ---------------------------------------------------------------------------
# Table-driven unit tests for select_training_samples
# ---------------------------------------------------------------------------


class TestSelectTrainingSamplesTableDriven:
    """Table-driven test suite for select_training_samples."""

    def test_empty_list_returns_empty(self) -> None:
        assert select_training_samples([], margin_s=60.0) == []

    def test_no_flags_returns_input_unchanged(self) -> None:
        samples = [_make_sample(float(i * 5)) for i in range(20)]
        selected = select_training_samples(samples, margin_s=60.0)
        assert len(selected) == len(samples)
        assert selected == samples
        # Object identity preserved
        for a, b in zip(selected, samples, strict=True):
            assert a is b

    def test_input_not_mutated(self) -> None:
        samples = [_make_sample(float(i * 5)) for i in range(10)]
        samples_copy = list(samples)
        select_training_samples(samples, margin_s=30.0)
        assert samples == samples_copy

    def test_flagged_run_with_margin_and_inclusive_boundary(self) -> None:
        # 10 flagged samples starting at t=1000, 5s spacing -> t=1000..1045
        # margin 60s -> run_start - margin = 940s.
        # At 5s spacing, 940s is exactly 12 samples before 1000s:
        # Samples from 940s to 995s (12 samples) lie in [940, 1000) and must be dropped.
        # Sample at 935s is < 940s and must be KEPT.
        clean_before = [_make_sample(float(t)) for t in range(800, 1000, 5)]  # 800..995 (40 samples)
        flagged_run = [_make_sample(float(t), during_incident=True) for t in range(1000, 1050, 5)]  # 10 samples
        clean_after = [_make_sample(float(t)) for t in range(1050, 1200, 5)]  # 30 samples

        stream = clean_before + flagged_run + clean_after
        selected = select_training_samples(stream, margin_s=60.0)

        # Expected kept:
        # Before: 800..935 inclusive (ts < 940). 940..995 dropped.
        expected_before = [s for s in clean_before if s.timestamp < 940.0]
        assert len(expected_before) == 28  # 40 - 12 = 28
        assert expected_before[-1].timestamp == 935.0

        # After: all 30 clean samples kept
        assert selected == expected_before + clean_after

    def test_margin_zero_drops_only_flagged_samples(self) -> None:
        s1 = _make_sample(10.0)
        s2 = _make_sample(15.0, during_incident=True)
        s3 = _make_sample(20.0, during_incident=True)
        s4 = _make_sample(25.0)
        s5 = _make_sample(30.0, llm_running=True)
        s6 = _make_sample(35.0)

        stream = [s1, s2, s3, s4, s5, s6]
        selected = select_training_samples(stream, margin_s=0.0)
        assert selected == [s1, s4, s6]

    def test_llm_running_dropped_without_creating_margin(self) -> None:
        s1 = _make_sample(10.0)
        s2 = _make_sample(15.0)
        s3 = _make_sample(20.0, llm_running=True)  # Should NOT drop s1 or s2
        s4 = _make_sample(25.0)

        stream = [s1, s2, s3, s4]
        selected = select_training_samples(stream, margin_s=10.0)
        assert selected == [s1, s2, s4]

    def test_two_separate_runs_with_separate_margins(self) -> None:
        # Run 1 at 100, margin 20 -> drops [80, 100)
        # Run 2 at 200, margin 20 -> drops [180, 200)
        # Sample at 150 is between margins and kept
        s_clean1 = _make_sample(70.0)  # kept
        s_margin1 = _make_sample(85.0)  # dropped
        s_run1 = _make_sample(100.0, during_incident=True)  # dropped
        s_clean_mid = _make_sample(150.0)  # kept
        s_margin2 = _make_sample(185.0)  # dropped
        s_run2 = _make_sample(200.0, during_incident=True)  # dropped
        s_clean2 = _make_sample(210.0)  # kept

        stream = [s_clean1, s_margin1, s_run1, s_clean_mid, s_margin2, s_run2, s_clean2]
        selected = select_training_samples(stream, margin_s=20.0)
        assert selected == [s_clean1, s_clean_mid, s_clean2]

    def test_overlapping_lead_ins(self) -> None:
        # Run 1 at 100, Run 2 at 110. Margin 30.
        # Run 1 margin: [70, 100). Run 2 margin: [80, 110).
        # Combined dropped: [70, 110).
        s_clean = _make_sample(60.0)  # kept (< 70)
        s_drop1 = _make_sample(70.0)  # dropped by run 1
        s_drop2 = _make_sample(75.0)  # dropped by run 1
        s_run1 = _make_sample(100.0, during_incident=True)
        s_run2 = _make_sample(110.0, during_incident=True)
        s_after = _make_sample(120.0)  # kept

        stream = [s_clean, s_drop1, s_drop2, s_run1, s_run2, s_after]
        selected = select_training_samples(stream, margin_s=30.0)
        assert selected == [s_clean, s_after]

    def test_run_at_very_start(self) -> None:
        # Stream starts with during_incident=True
        s_run = _make_sample(10.0, during_incident=True)
        s_clean = _make_sample(20.0)
        selected = select_training_samples([s_run, s_clean], margin_s=30.0)
        assert selected == [s_clean]

    def test_run_at_very_end(self) -> None:
        # Stream ends with during_incident=True
        s_clean1 = _make_sample(10.0)
        s_margin = _make_sample(25.0)
        s_run = _make_sample(30.0, during_incident=True)
        selected = select_training_samples([s_clean1, s_margin, s_run], margin_s=10.0)
        assert selected == [s_clean1]

    def test_two_flagged_samples_separated_by_one_unflagged_are_two_runs(self) -> None:
        # t=50: during_incident -> run 1 (margin [35, 50))
        # t=60: unflagged -> dropped by run 2 margin [55, 70)
        # t=70: during_incident -> run 2
        s1 = _make_sample(0.0)
        s_run1 = _make_sample(50.0, during_incident=True)
        s_mid = _make_sample(60.0)  # dropped by run 2 margin [55, 70)
        s_run2 = _make_sample(70.0, during_incident=True)
        s_end = _make_sample(80.0)

        stream = [s1, s_run1, s_mid, s_run2, s_end]
        selected = select_training_samples(stream, margin_s=15.0)
        assert selected == [s1, s_end]


class TestSelectTrainingSamplesValidation:
    """Validation guards on select_training_samples."""

    def test_negative_margin_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="margin_s"):
            select_training_samples([_make_sample(1.0)], margin_s=-1.0)

    def test_nan_margin_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="margin_s"):
            select_training_samples([_make_sample(1.0)], margin_s=float("nan"))

    def test_infinite_margin_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="margin_s"):
            select_training_samples([_make_sample(1.0)], margin_s=float("inf"))

    def test_unsorted_timestamps_raises_value_error(self) -> None:
        s1 = _make_sample(10.0)
        s2 = _make_sample(5.0)  # Decreasing!
        with pytest.raises(ValueError, match="timestamps must be non-decreasing"):
            select_training_samples([s1, s2], margin_s=5.0)

    def test_nan_timestamp_raises_value_error(self) -> None:
        s = _make_sample(float("nan"))
        with pytest.raises(ValueError, match="finite"):
            select_training_samples([s], margin_s=5.0)


# ---------------------------------------------------------------------------
# Property-based tests with Hypothesis
# ---------------------------------------------------------------------------


class TestSelectTrainingSamplesProperties:
    """Property-based verification of invariants."""

    @settings(derandomize=True, deadline=None, max_examples=100)
    @given(
        st.lists(
            st.tuples(
                st.floats(min_value=0.0, max_value=10000.0),
                st.booleans(),
                st.booleans(),
            ),
            min_size=0,
            max_size=50,
        ),
        st.floats(min_value=0.0, max_value=300.0),
    )
    def test_oracle_equivalence_and_invariants(
        self,
        raw_samples: list[tuple[float, bool, bool]],
        margin_s: float,
    ) -> None:
        # Sort by timestamp to satisfy non-decreasing requirement
        sorted_tuples = sorted(raw_samples, key=lambda x: x[0])
        samples = [
            _make_sample(ts, during_incident=inc, llm_running=llm)
            for ts, inc, llm in sorted_tuples
        ]

        result = select_training_samples(samples, margin_s)
        expected = naive_select_oracle(samples, margin_s)

        # Exact equivalence to oracle
        assert result == expected

        # Invariant 1: No flagged samples in output
        for s in result:
            assert not s.during_incident
            assert not s.llm_running

        # Invariant 2: Output is an order-preserving subsequence of input
        it = iter(samples)
        for r in result:
            assert any(s is r for s in it)

        # Invariant 3: Larger margin never returns more samples
        larger_margin = margin_s + 50.0
        result_larger = select_training_samples(samples, larger_margin)
        assert len(result_larger) <= len(result)

        # Invariant 4: Margin 0 equals "filter out flagged"
        res_m0 = select_training_samples(samples, 0.0)
        assert res_m0 == [s for s in samples if not s.during_incident and not s.llm_running]


# ---------------------------------------------------------------------------
# Retrainer unit tests
# ---------------------------------------------------------------------------


class TestRetrainer:
    """Unit tests for Retrainer."""

    def test_calls_source_with_window_and_exclude_flagged_false(self) -> None:
        clock = FakeClock(10000.0)
        settings = DetectorSettings(
            min_train_samples=100,
            train_window_s=3600.0,
            exclusion_margin_s=60.0,
        )
        source = InMemoryTrainingSource([])
        retrainer = Retrainer(source, settings, clock)

        result = retrainer.retrain()
        assert result is None
        assert len(source.calls) == 1
        since, exclude_flagged = source.calls[0]
        assert since == 10000.0 - 3600.0
        assert exclude_flagged is False

    def test_fewer_than_min_train_samples_returns_none(self) -> None:
        clock = FakeClock(10000.0)
        settings = DetectorSettings(min_train_samples=100)
        # Only 50 clean samples
        samples = [_make_sample(float(t)) for t in range(50)]
        source = InMemoryTrainingSource(samples)
        retrainer = Retrainer(source, settings, clock)

        assert retrainer.retrain() is None

    def test_successful_retrain_produces_bundle(self) -> None:
        clock = FakeClock(10000.0)
        settings = DetectorSettings(
            min_train_samples=100,
            train_window_s=10000.0,
            exclusion_margin_s=50.0,
            seed=42,
        )

        clean1 = generate_normal(120, config=SyntheticConfig(seed=42, start_ts=0.0))
        flagged = [
            _make_sample(float(600 + i * 5), during_incident=True, cpu=50.0)
            for i in range(10)
        ]
        clean2 = generate_normal(20, config=SyntheticConfig(seed=43, start_ts=700.0))

        source = InMemoryTrainingSource(clean1 + flagged + clean2)
        retrainer = Retrainer(source, settings, clock)

        bundle = retrainer.retrain()
        assert bundle is not None
        assert isinstance(bundle, ModelBundle)
        assert bundle.trained_at == 10000.0
        assert bundle.n_samples >= 100
        # Expected count matches select_training_samples exact output
        expected_selected = select_training_samples(
            clean1 + flagged + clean2,
            margin_s=settings.exclusion_margin_s,
        )
        assert bundle.n_samples == len(expected_selected)

    def test_degenerate_constant_data_raises_model_error(self) -> None:
        clock = FakeClock(10000.0)
        settings = DetectorSettings(min_train_samples=100)
        # All samples identical -> zero variance -> fit_bundle raises ModelError
        samples = [_make_sample(float(t), cpu=20.0, ram=40.0, disk=50.0, growth=0.0, net=100.0) for t in range(150)]
        source = InMemoryTrainingSource(samples)
        retrainer = Retrainer(source, settings, clock)

        with pytest.raises(ModelError):
            retrainer.retrain()

    def test_source_exception_propagates(self) -> None:
        clock = FakeClock(10000.0)
        settings = DetectorSettings()

        class FaultySource:
            def training_window(self, since: float, exclude_flagged: bool = True) -> list[Sample]:
                raise RuntimeError("database corrupted")

        retrainer = Retrainer(FaultySource(), settings, clock)  # type: ignore[arg-type]
        with pytest.raises(RuntimeError, match="database corrupted"):
            retrainer.retrain()
