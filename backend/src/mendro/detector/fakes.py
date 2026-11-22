"""In-memory fakes for detector ports used in testing."""

from collections.abc import Callable, Sequence

from mendro.detector.ports import ModelError, Scorer, ScoreSink, TrainingSource
from mendro.detector.thresholds import Thresholds
from mendro.detector.types import DetectionLevel
from mendro.models import Sample


class FakeScorer(Scorer):
    """Fake Scorer recording evaluated samples and returning scripted scores."""

    def __init__(
        self,
        thresholds: Thresholds,
        trained_at: float,
        script: Sequence[float | ModelError] | Callable[[Sample], float],
    ) -> None:
        self._thresholds = thresholds
        self._trained_at = trained_at
        self._script = script
        self._idx = 0
        self.scored: list[Sample] = []

    @property
    def thresholds(self) -> Thresholds:
        """Return calibrated thresholds."""
        return self._thresholds

    @property
    def trained_at(self) -> float:
        """Return model training timestamp."""
        return self._trained_at

    def score_sample(self, sample: Sample) -> float:
        """Score sample, record it, and return next scripted score or raise error."""
        self.scored.append(sample)
        if callable(self._script):
            return float(self._script(sample))
        if self._idx >= len(self._script):
            raise IndexError("FakeScorer script exhausted")
        val = self._script[self._idx]
        self._idx += 1
        if isinstance(val, Exception):
            raise val
        return float(val)


class InMemoryTrainingSource(TrainingSource):
    """In-memory training source replaying samples."""

    def __init__(self, samples: list[Sample] | None = None) -> None:
        self.samples: list[Sample] = list(samples) if samples is not None else []
        self.calls: list[tuple[float, bool]] = []

    def training_window(self, since: float, exclude_flagged: bool = True) -> list[Sample]:
        """Return matching samples since timestamp in chronological order."""
        self.calls.append((since, exclude_flagged))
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
