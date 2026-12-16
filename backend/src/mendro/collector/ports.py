"""Protocols, data models, and exceptions for the system metric collector."""

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from mendro.models import Sample


class ReadError(Exception):
    """Exception raised when reading raw system metrics fails."""


class ExportError(Exception):
    """Exception raised when exporting metric samples fails."""


class RawReading(BaseModel):
    """Frozen raw reading of system metrics before rate calculation.

    All percentage metrics are finite floats clamped to [0.0, 100.0].
    net_bytes_total represents non-negative cumulative network bytes.
    """

    model_config = ConfigDict(frozen=True)

    cpu_pct: float = Field(ge=0.0, le=100.0, allow_inf_nan=False)
    ram_pct: float = Field(ge=0.0, le=100.0, allow_inf_nan=False)
    disk_pct: float = Field(ge=0.0, le=100.0, allow_inf_nan=False)
    net_bytes_total: int = Field(ge=0)


@runtime_checkable
class RawReader(Protocol):
    """Protocol for reading raw hardware metrics."""

    def prime(self) -> None:
        """Prime the underlying counter readings once before sampling starts."""
        ...

    def read(self) -> RawReading:
        """Read fresh raw system metrics.

        Returns:
            RawReading: Frozen snapshot of current raw readings.

        Raises:
            ReadError: If reading counters from the OS/hardware fails.
        """
        ...


@runtime_checkable
class FlagProvider(Protocol):
    """Protocol for querying active operational flags."""

    def during_incident(self) -> bool:
        """Return True if an incident is currently open and being managed."""
        ...

    def llm_running(self) -> bool:
        """Return True if local LLM inference is currently executing."""
        ...


@runtime_checkable
class SampleStore(Protocol):
    """Protocol for storing metric samples."""

    def add(self, sample: Sample) -> None:
        """Persist a collected metric sample.

        Args:
            sample: The frozen metric sample to store.
        """
        ...


@runtime_checkable
class SampleExporter(Protocol):
    """Protocol for exporting metric samples (e.g., OpenTelemetry)."""

    def export(self, sample: Sample) -> None:
        """Export a collected metric sample.

        Args:
            sample: The frozen metric sample to export.
        """
        ...


@runtime_checkable
class SamplePruner(Protocol):
    """Protocol for retention-based pruning of metric samples."""

    def prune(self, older_than: float) -> int:
        """Delete samples with timestamp strictly less than older_than.

        Args:
            older_than: POSIX timestamp cutoff.

        Returns:
            int: Number of samples deleted.
        """
        ...


@runtime_checkable
class TrackerFeed(Protocol):
    """Protocol for a read-only tracker feed sampled on collector cadence."""

    def sample_once(self) -> None:
        """Sample tracked targets once."""
        ...


class NullFlags:
    """Default FlagProvider implementation returning False for all flags."""

    def during_incident(self) -> bool:
        """Return False indicating no incident is active."""
        return False

    def llm_running(self) -> bool:
        """Return False indicating no LLM workload is running."""
        return False
