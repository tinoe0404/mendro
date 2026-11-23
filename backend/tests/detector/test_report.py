"""Tests for detection report metrics, scoring, and aggregation."""

from __future__ import annotations

import hypothesis.strategies as st
import pytest
from hypothesis import given
from hypothesis import settings as h_settings

from mendro.collector.fakes import make_sample
from mendro.config.settings import DetectorSettings
from mendro.detector.limits import FixedLimits
from mendro.detector.model import fit_bundle, score_samples
from mendro.detector.ports import Scorer
from mendro.detector.report import (
    CriterionResult,
    PrecomputedScorer,
    ReportConfig,
    ReportCriteria,
    evaluate_criteria,
    fault_metrics,
    normal_metrics,
    run_report,
    run_stream,
    seeds_for,
    window_scores,
)
from mendro.detector.synthetic import (
    FaultLabel,
    SyntheticConfig,
    generate_faulty,
    generate_normal,
)
from mendro.detector.thresholds import Thresholds
from mendro.detector.types import (
    Detection,
    DetectionLevel,
    DetectionMode,
    DetectionSource,
    EventType,
    IncidentEvent,
)
from mendro.models import FaultType

_DEFAULT_LIMITS = FixedLimits(
    cpu_pct=90.0,
    ram_pct=90.0,
    disk_pct=90.0,
    disk_growth_pct_per_min=50.0,
)


def _make_detection(
    ts: float,
    *,
    score: float | None = 0.1,
    level: DetectionLevel = DetectionLevel.NORMAL,
    source: DetectionSource = DetectionSource.NONE,
    mode: DetectionMode = DetectionMode.MODEL,
    events: tuple[IncidentEvent, ...] = (),
    incident_open: bool = False,
) -> Detection:
    """Helper to build a valid Detection."""
    if source in (DetectionSource.MODEL, DetectionSource.LIMIT) and level == DetectionLevel.NORMAL:
        level = DetectionLevel.UPPER
    if level == DetectionLevel.NORMAL:
        source = DetectionSource.NONE
    elif source == DetectionSource.NONE:
        source = DetectionSource.MODEL
    if mode == DetectionMode.COLD_START:
        score = None
    elif score is None:
        score = 0.1
    return Detection(
        timestamp=ts,
        score=score,
        level=level,
        source=source,
        mode=mode,
        events=events,
        incident_open=incident_open,
    )


class TestConfigAndSeeds:
    def test_report_config_defaults_and_validation(self) -> None:
        cfg = ReportConfig()
        assert cfg.seeds == 5
        assert cfg.train_samples == 17_280
        assert cfg.normal_samples == 120_960
        assert cfg.fault_samples == 3_000
        assert cfg.fault_onset_index == 1_000
        assert cfg.fault_duration_samples == 1_000
        assert cfg.base_seed == 1234

    def test_report_config_validation_errors(self) -> None:
        # onset + duration >= fault_samples
        with pytest.raises(ValueError, match="recovery tail"):
            ReportConfig(fault_samples=1000, fault_onset_index=500, fault_duration_samples=500)

        # seeds < 1
        with pytest.raises(ValueError):
            ReportConfig(seeds=0)

        # train_samples < min_train_samples
        with pytest.raises(ValueError, match="min_train_samples"):
            ReportConfig(train_samples=50)

        # normal_samples < 1000
        with pytest.raises(ValueError, match="normal_samples"):
            ReportConfig(normal_samples=500)

    def test_seeds_for_distinctness_and_control_sharing(self) -> None:
        seeds0 = seeds_for(1234, 0)
        seeds1 = seeds_for(1234, 1)

        # Seeds within a seed set are all distinct
        all_seeds_0 = [seeds0.train, seeds0.normal] + list(seeds0.faults.values())
        assert len(all_seeds_0) == len(set(all_seeds_0)) == 7

        # Seeds across indices differ
        assert seeds0.train != seeds1.train
        assert seeds0.normal != seeds1.normal

        # Control intentionally uses the fault's seed (guaranteed by definition)
        for ft in seeds0.faults:
            assert seeds0.control_for(ft) == seeds0.faults[ft]


class TestPrecomputedScorer:
    def test_precomputed_scorer_satisfies_protocol(self) -> None:
        thresholds = Thresholds(lower=0.1, upper=0.2)
        scores = {100.0: 0.15, 105.0: 0.25}
        scorer = PrecomputedScorer(thresholds=thresholds, trained_at=50.0, scores=scores)

        assert isinstance(scorer, Scorer)
        assert scorer.thresholds == thresholds
        assert scorer.trained_at == 50.0

        sample = make_sample(timestamp=100.0)
        assert scorer.score_sample(sample) == 0.15

        unknown_sample = make_sample(timestamp=999.0)
        with pytest.raises(ValueError, match="unknown timestamp"):
            scorer.score_sample(unknown_sample)

    def test_batch_equivalence(self) -> None:
        """run_stream with PrecomputedScorer yields identical detections as real ModelBundle."""
        settings = DetectorSettings(n_estimators=20, min_train_samples=100)
        train_samples = generate_normal(150, config=SyntheticConfig(seed=42))
        bundle = fit_bundle(train_samples, settings)

        stream_samples = generate_normal(300, config=SyntheticConfig(seed=99))
        scores = score_samples(bundle, stream_samples)
        score_map = {s.timestamp: float(sc) for s, sc in zip(stream_samples, scores, strict=True)}
        precomputed = PrecomputedScorer(
            thresholds=bundle.thresholds,
            trained_at=bundle.trained_at,
            scores=score_map,
        )

        detections_bundle = run_stream(stream_samples, bundle, _DEFAULT_LIMITS, settings)
        detections_precomputed = run_stream(stream_samples, precomputed, _DEFAULT_LIMITS, settings)

        assert len(detections_bundle) == len(detections_precomputed)
        for d1, d2 in zip(detections_bundle, detections_precomputed, strict=True):
            assert d1.timestamp == d2.timestamp
            assert d1.score == pytest.approx(d2.score)
            assert d1.level == d2.level
            assert d1.source == d2.source
            assert d1.mode == d2.mode
            assert d1.events == d2.events
            assert d1.incident_open == d2.incident_open


class TestMetrics:
    def test_window_scores(self) -> None:
        thresholds = Thresholds(lower=0.2, upper=0.4)
        label = FaultLabel(fault_type=FaultType.DISK_TEMP_FILES, onset_ts=10.0, end_ts=30.0)

        timestamps = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0]
        # In-window timestamps are 10.0, 15.0, 20.0, 25.0 (4 samples)
        scores = [0.0, 0.1, 0.25, 0.35, 0.45, 0.5, 0.6]

        ws = window_scores(scores, label, timestamps, thresholds)
        # Window scores: [0.1, 0.25, 0.35, 0.45]
        # median of [0.1, 0.25, 0.35, 0.45] = (0.25 + 0.35)/2 = 0.30
        assert ws.median == pytest.approx(0.30)
        assert ws.max_score == pytest.approx(0.45)
        # above lower (> 0.2): 0.25, 0.35, 0.45 -> 3 of 4 = 0.75
        assert ws.above_lower_share == pytest.approx(0.75)
        # above upper (> 0.4): 0.45 -> 1 of 4 = 0.25
        assert ws.above_upper_share == pytest.approx(0.25)

    def test_fault_metrics_attributable_detection(self) -> None:
        label = FaultLabel(fault_type=FaultType.MEMORY_LEAK, onset_ts=100.0, end_ts=200.0)

        # 1. Fault has READY inside window, control has NONE -> detected=True
        fault_dets = [
            _make_detection(50.0),
            _make_detection(100.0, incident_open=True),
            _make_detection(
                120.0,
                source=DetectionSource.MODEL,
                events=(IncidentEvent(type=EventType.READY_FOR_PLANNING, seq=1, timestamp=120.0),),
                incident_open=True,
            ),
            _make_detection(250.0, incident_open=False),
        ]
        ctrl_dets = [
            _make_detection(50.0),
            _make_detection(100.0),
            _make_detection(120.0),
            _make_detection(250.0),
        ]

        fm = fault_metrics(fault_dets, ctrl_dets, label)
        assert fm.ready_raw is True
        assert fm.control_ready_in_window is False
        assert fm.detected is True
        assert fm.time_to_ready_s == pytest.approx(20.0)
        assert fm.time_to_open_s == pytest.approx(0.0)
        assert fm.ready_source == DetectionSource.MODEL
        assert fm.recovered is True

        # 2. Control ALSO has READY in window -> ready_raw=True, detected=False
        ctrl_dets_ready = [
            _make_detection(50.0),
            _make_detection(100.0),
            _make_detection(
                150.0,
                events=(IncidentEvent(type=EventType.READY_FOR_PLANNING, seq=1, timestamp=150.0),),
            ),
            _make_detection(250.0),
        ]
        fm2 = fault_metrics(fault_dets, ctrl_dets_ready, label)
        assert fm2.ready_raw is True
        assert fm2.control_ready_in_window is True
        assert fm2.detected is False

        # 3. READY outside window is ignored
        fault_dets_outside = [
            _make_detection(
                50.0,
                events=(IncidentEvent(type=EventType.READY_FOR_PLANNING, seq=1, timestamp=50.0),),
            ),
            _make_detection(100.0),
            _make_detection(200.0),
        ]
        fm3 = fault_metrics(fault_dets_outside, ctrl_dets, label)
        assert fm3.ready_raw is False
        assert fm3.detected is False
        assert fm3.time_to_ready_s is None
        assert fm3.ready_source is None

    def test_normal_metrics_rates_and_counts(self) -> None:
        # 7200 seconds total (1440 samples at 5.0s interval) = 2.0 hours
        # 2 opens, 1 ready
        interval_s = 5.0
        detections = []
        for i in range(1440):
            ts = i * interval_s
            lvl = DetectionLevel.UPPER if i in (10, 20) else DetectionLevel.NORMAL
            src = (
                DetectionSource.MODEL
                if i == 10
                else DetectionSource.LIMIT
                if i == 20
                else DetectionSource.NONE
            )
            evs: tuple[IncidentEvent, ...] = ()
            if i == 10:
                evs = (IncidentEvent(type=EventType.OPENED, seq=1, timestamp=ts),)
            elif i == 20:
                evs = (
                    IncidentEvent(type=EventType.READY_FOR_PLANNING, seq=1, timestamp=ts),
                    IncidentEvent(type=EventType.OPENED, seq=2, timestamp=ts),
                )
            detections.append(_make_detection(ts, level=lvl, source=src, events=evs))

        nm = normal_metrics(detections, interval_s)
        assert nm.hours == pytest.approx(2.0)
        assert nm.opens == 2
        assert nm.readys == 1
        assert nm.opens_per_hour == pytest.approx(1.0)
        assert nm.readys_per_hour == pytest.approx(0.5)
        assert nm.readys_by_model == 0
        assert nm.readys_by_limit == 1
        assert nm.above_upper_share == pytest.approx(2 / 1440)


class TestReportDeterminismAndModes:
    def test_control_equivalence(self) -> None:
        """Control series equals faulty series outside fault window and growth margin."""
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        labelled = generate_faulty(
            FaultType.DISK_TEMP_FILES,
            n_samples=1000,
            onset_index=300,
            duration_samples=300,
            config=cfg,
        )
        fault_samples = labelled.samples
        ctrl_samples = generate_normal(1000, config=cfg)

        # Before onset, exactly identical
        for i in range(300):
            assert fault_samples[i] == ctrl_samples[i]

    def test_run_report_small_bounded_determinism(self) -> None:
        cfg = ReportConfig(
            seeds=2,
            train_samples=200,
            normal_samples=1000,
            fault_samples=800,
            fault_onset_index=200,
            fault_duration_samples=200,
            base_seed=999,
            detector_settings=DetectorSettings(n_estimators=20, min_train_samples=100),
        )
        rep1 = run_report(cfg, _DEFAULT_LIMITS)
        rep2 = run_report(cfg, _DEFAULT_LIMITS)

        # Deterministic
        assert rep1.summary == rep2.summary
        assert rep1.thresholds == rep2.thresholds


class TestReportCriteria:
    def test_criteria_evaluation(self) -> None:
        # Build mock summary
        cfg = ReportConfig(
            seeds=2,
            train_samples=200,
            normal_samples=1000,
            fault_samples=800,
            fault_onset_index=200,
            fault_duration_samples=200,
            detector_settings=DetectorSettings(n_estimators=20, min_train_samples=100),
        )
        report = run_report(cfg, _DEFAULT_LIMITS)

        # Empty criteria returns empty list
        empty_crit = ReportCriteria()
        assert evaluate_criteria(report.summary, empty_crit) == []

        # Criteria passing / failing
        crit = ReportCriteria(
            min_detection_rate=0.5,
            max_false_ready_per_hour=100.0,
            max_false_open_per_hour=500.0,
        )
        results = evaluate_criteria(report.summary, crit)
        assert len(results) == 3
        for res in results:
            assert isinstance(res, CriterionResult)
            assert isinstance(res.passed, bool)


class TestHypothesisPropertyMetrics:
    @given(
        st.lists(
            st.tuples(
                st.floats(min_value=0.0, max_value=1.0),
                st.sampled_from(DetectionLevel),
                st.sampled_from(DetectionSource),
                st.booleans(),
            ),
            min_size=1,
            max_size=50,
        )
    )
    @h_settings(derandomize=True, deadline=None)
    def test_normal_metrics_invariants(
        self, samples_spec: list[tuple[float, DetectionLevel, DetectionSource, bool]]
    ) -> None:
        detections: list[Detection] = []
        for i, (score, level, source, has_ready) in enumerate(samples_spec):
            events = (
                (IncidentEvent(type=EventType.READY_FOR_PLANNING, seq=1, timestamp=float(i * 5.0)),)
                if has_ready
                else ()
            )
            d = _make_detection(
                float(i * 5.0),
                score=score,
                level=level,
                source=source,
                events=events,
            )
            detections.append(d)

        nm = normal_metrics(detections, 5.0)
        assert nm.hours > 0
        assert nm.opens_per_hour >= 0
        assert nm.readys_per_hour >= 0
        assert 0.0 <= nm.above_lower_share <= 1.0
        assert 0.0 <= nm.above_upper_share <= 1.0
        if nm.model_share is not None:
            assert 0.0 <= nm.model_share <= 1.0
