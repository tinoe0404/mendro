"""Protocols defining data source and sink boundaries for the detector."""

from typing import Protocol, runtime_checkable

from mendro.detector.types import DetectionLevel
from mendro.models import Sample


@runtime_checkable
class TrainingSource(Protocol):
    """Protocol for querying historical samples for model retraining."""

    def training_window(self, since: float, exclude_flagged: bool = True) -> list[Sample]:
        """Return metric samples recorded since timestamp in chronological order.

        Args:
            since: Inclusive start timestamp in POSIX seconds. Must be finite.
            exclude_flagged: When True, omits samples where during_incident or
                llm_running is True. Note: The Retrainer calls this method with
                exclude_flagged=False, relying on in-memory selection to also
                exclude lead-in safety margins before incident runs.

        Returns:
            list[Sample]: Chronologically ordered list of samples.

        Raises:
            ValueError: If since is not a finite number.
            StorageError: If repository is closed or the underlying store fails.
        """
        ...


@runtime_checkable
class ScoreSink(Protocol):
    """Protocol for persisting detection results."""

    def write_detection(self, timestamp: float, score: float | None, level: DetectionLevel) -> None:
        """Persist anomaly score and detection level for a sample.

        Args:
            timestamp: POSIX timestamp matching the metric sample row.
            score: Computed anomaly score, or None during cold start.
            level: Final evaluated detection level.

        Raises:
            ValueError: If timestamp or score is non-finite.
            StorageError: If the target sample row does not exist or write fails.
        """
        ...
