"""In-memory fakes for detector ports used in testing."""

from mendro.detector.ports import ScoreSink, TrainingSource
from mendro.detector.types import DetectionLevel
from mendro.models import Sample


class InMemoryTrainingSource(TrainingSource):
    """In-memory training source replaying samples."""

    def __init__(self, samples: list[Sample] | None = None) -> None:
        self.samples: list[Sample] = list(samples) if samples is not None else []

    def training_window(self, since: float, exclude_flagged: bool = True) -> list[Sample]:
        """Return matching samples since timestamp in chronological order."""
        result: list[Sample] = []
        for s in self.samples:
            if s.timestamp >= since:
                if exclude_flagged and (s.during_incident or s.llm_running):
                    continue
                result.append(s)
        return result


class RecordingScoreSink(ScoreSink):
    """Recording sink capturing write_detection calls in memory."""

    def __init__(self) -> None:
        self.calls: list[tuple[float, float | None, DetectionLevel]] = []

    def write_detection(self, timestamp: float, score: float | None, level: DetectionLevel) -> None:
        """Record detection call."""
        self.calls.append((timestamp, score, level))
