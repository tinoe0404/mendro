"""Test doubles and fakes for collector interfaces."""

from collections.abc import Sequence
from typing import Any

from mendro.collector.ports import (
    RawReading,
    ReadError,
)
from mendro.models.core import Sample


def make_sample(**overrides: Any) -> Sample:
    """Create a valid Sample with sensible test defaults.

    Args:
        **overrides: Any keyword arguments to override defaults.

    Returns:
        Sample: Frozen metric sample instance.
    """
    defaults: dict[str, Any] = {
        "timestamp": 100.0,
        "cpu_pct": 10.0,
        "ram_pct": 20.0,
        "disk_pct": 30.0,
        "disk_growth_pct_per_min": 0.0,
        "net_kbps": 100.0,
        "during_incident": False,
        "llm_running": False,
    }
    defaults.update(overrides)
    return Sample(**defaults)


def make_reading(**overrides: Any) -> RawReading:
    """Create a valid RawReading with sensible test defaults.

    Args:
        **overrides: Any keyword arguments to override defaults.

    Returns:
        RawReading: Immutable raw reading instance.
    """
    defaults: dict[str, Any] = {
        "cpu_pct": 10.0,
        "ram_pct": 20.0,
        "disk_pct": 30.0,
        "net_bytes_total": 1000,
    }
    defaults.update(overrides)
    return RawReading(**defaults)


class FakeReader:
    """Fake hardware reader replaying a scripted sequence of readings or errors."""

    def __init__(self, sequence: Sequence[RawReading | ReadError] | None = None) -> None:
        """Initialize with an optional sequence of RawReading or ReadError items.

        Args:
            sequence: Scripted list of items to return or raise on read().
        """
        self._sequence: list[RawReading | ReadError] = list(sequence or [])
        self._index: int = 0
        self.prime_calls: int = 0
        self.read_calls: int = 0

    def prime(self) -> None:
        """Record a prime invocation."""
        self.prime_calls += 1

    def read(self) -> RawReading:
        """Return the next RawReading or raise the next ReadError in sequence.

        Returns:
            RawReading: The next scripted raw reading.

        Raises:
            ReadError: The next scripted error, or 'script exhausted' when list empty.
        """
        self.read_calls += 1
        if self._index >= len(self._sequence):
            raise ReadError("script exhausted")

        item = self._sequence[self._index]
        self._index += 1

        if isinstance(item, ReadError):
            raise item
        return item


class FakeFlags:
    """Fake FlagProvider with directly settable incident and llm attributes."""

    def __init__(self, incident: bool = False, llm: bool = False) -> None:
        """Initialize flags with default False values."""
        self.incident: bool = incident
        self.llm: bool = llm

    def during_incident(self) -> bool:
        """Return the configured incident flag."""
        return self.incident

    def llm_running(self) -> bool:
        """Return the configured LLM running flag."""
        return self.llm


class _FailOnDemand:
    """Mixin providing configurable fail-on-demand behavior for test doubles."""

    fail_next: int | bool

    def _trigger_fail_if_active(self, error_message: str) -> None:
        if self.fail_next:
            if isinstance(self.fail_next, int) and not isinstance(self.fail_next, bool):
                self.fail_next -= 1
            raise RuntimeError(error_message)


class InMemorySampleStore(_FailOnDemand):
    """In-memory sample store for testing persistence and failure isolation."""

    def __init__(self) -> None:
        """Initialize an empty in-memory store."""
        self.samples: list[Sample] = []
        self.fail_next = 0

    def add(self, sample: Sample) -> None:
        """Record sample or raise error if fail_next is set.

        Args:
            sample: The sample to record.

        Raises:
            RuntimeError: If fail_next is truthy.
        """
        self._trigger_fail_if_active("store down")
        self.samples.append(sample)


class RecordingExporter(_FailOnDemand):
    """In-memory sample exporter for testing export and failure isolation."""

    def __init__(self) -> None:
        """Initialize an empty exporter."""
        self.samples: list[Sample] = []
        self.fail_next = 0

    def export(self, sample: Sample) -> None:
        """Record exported sample or raise error if fail_next is set.

        Args:
            sample: The sample to export.

        Raises:
            RuntimeError: If fail_next is truthy.
        """
        self._trigger_fail_if_active("exporter down")
        self.samples.append(sample)
