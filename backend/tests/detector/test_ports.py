"""Tests for detector ports and fakes in backend/src/mendro/detector/ports.py."""

from mendro.collector.fakes import make_sample
from mendro.detector.fakes import FakeScorer, InMemoryTrainingSource, RecordingScoreSink
from mendro.detector.ports import ModelError, Scorer, ScoreSink, TrainingSource
from mendro.detector.thresholds import Thresholds
from mendro.detector.types import DetectionLevel


class TestPorts:
    def test_in_memory_training_source_satisfies_protocol(self) -> None:
        source = InMemoryTrainingSource([])
        assert isinstance(source, TrainingSource)

    def test_recording_score_sink_satisfies_protocol(self) -> None:
        sink = RecordingScoreSink()
        assert isinstance(sink, ScoreSink)

    def test_fake_scorer_satisfies_protocol(self) -> None:
        scorer = FakeScorer(
            thresholds=Thresholds(lower=1.0, upper=2.0),
            trained_at=100.0,
            script=[0.5],
        )
        assert isinstance(scorer, Scorer)

    def test_model_bundle_satisfies_scorer_protocol(self) -> None:
        from mendro.detector.model import ModelBundle

        # Create a dummy bundle to test runtime checkable protocol satisfaction
        bundle = ModelBundle(
            forest=object(),
            lower=1.0,
            upper=2.0,
            trained_at=100.0,
            n_samples=10,
        )
        assert isinstance(bundle, Scorer)

    def test_fake_scorer_with_list_and_callable(self) -> None:
        t = Thresholds(lower=1.0, upper=2.0)
        s1 = make_sample(timestamp=10.0)
        s2 = make_sample(timestamp=15.0)

        # List of floats and ModelError
        scorer1 = FakeScorer(thresholds=t, trained_at=100.0, script=[0.5, ModelError("failed")])
        assert scorer1.thresholds == t
        assert scorer1.trained_at == 100.0
        assert scorer1.score_sample(s1) == 0.5
        import pytest

        with pytest.raises(ModelError, match="failed"):
            scorer1.score_sample(s2)
        assert scorer1.scored == [s1, s2]

        # Callable
        scorer2 = FakeScorer(thresholds=t, trained_at=200.0, script=lambda s: s.timestamp * 0.1)
        assert scorer2.score_sample(s1) == 1.0
        assert scorer2.score_sample(s2) == 1.5
        assert scorer2.scored == [s1, s2]

    def test_in_memory_training_source_filtering(self) -> None:
        s1 = make_sample(timestamp=100.0, during_incident=False, llm_running=False)
        s2 = make_sample(timestamp=110.0, during_incident=True, llm_running=False)
        s3 = make_sample(timestamp=120.0, during_incident=False, llm_running=True)
        s4 = make_sample(timestamp=130.0, during_incident=False, llm_running=False)

        source = InMemoryTrainingSource([s1, s2, s3, s4])

        # exclude_flagged=True omits flagged samples
        clean = source.training_window(since=105.0, exclude_flagged=True)
        assert clean == [s4]

        # exclude_flagged=False includes flagged samples
        all_samples = source.training_window(since=105.0, exclude_flagged=False)
        assert all_samples == [s2, s3, s4]

    def test_recording_score_sink_records_calls(self) -> None:
        sink = RecordingScoreSink()
        assert sink.calls == []

        sink.write_detection(100.0, None, DetectionLevel.NORMAL)
        sink.write_detection(105.0, 0.85, DetectionLevel.UPPER)

        assert len(sink.calls) == 2
        assert sink.calls[0] == (100.0, None, DetectionLevel.NORMAL)
        assert sink.calls[1] == (105.0, 0.85, DetectionLevel.UPPER)
