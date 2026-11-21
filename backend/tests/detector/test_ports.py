"""Tests for detector ports and fakes in backend/src/mendro/detector/ports.py."""

from mendro.collector.fakes import make_sample
from mendro.detector.fakes import InMemoryTrainingSource, RecordingScoreSink
from mendro.detector.ports import ScoreSink, TrainingSource
from mendro.detector.types import DetectionLevel


class TestPorts:
    def test_in_memory_training_source_satisfies_protocol(self) -> None:
        source = InMemoryTrainingSource([])
        assert isinstance(source, TrainingSource)

    def test_recording_score_sink_satisfies_protocol(self) -> None:
        sink = RecordingScoreSink()
        assert isinstance(sink, ScoreSink)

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
