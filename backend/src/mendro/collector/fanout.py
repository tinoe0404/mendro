"""Fan-out composite exporter delivering metric samples to multiple consumers.

Provides failure isolation between independent sample exporters (e.g., OpenTelemetry
and internal anomaly detection). One failing consumer never prevents subsequent
consumers from receiving the sample.
"""

from __future__ import annotations

from collections.abc import Sequence

from mendro.collector.ports import ExportError, SampleExporter
from mendro.models.core import Sample

__all__ = ["FanOutExporter"]


class FanOutExporter:
    """SampleExporter composite dispatching samples to an ordered sequence of child exporters.

    Failure Isolation:
        Each child exporter's `export()` is executed in sequence. If a child raises an
        Exception, the error is recorded and subsequent children continue to execute.
        After all children have been invoked, if any exceptions were caught, a single
        `ExportError` is raised summarizing all failures, chained from the first failure.
        Critical system signals (KeyboardInterrupt, SystemExit) are BaseExceptions and
        propagate immediately without executing subsequent children.
    """

    def __init__(self, exporters: Sequence[SampleExporter]) -> None:
        """Initialize FanOutExporter with an ordered sequence of exporters.

        Args:
            exporters: Non-empty sequence of child SampleExporter instances.

        Raises:
            ValueError: If exporters sequence is empty.
        """
        if not exporters:
            raise ValueError("exporters sequence cannot be empty")
        self._exporters: tuple[SampleExporter, ...] = tuple(exporters)

    @property
    def exporters(self) -> tuple[SampleExporter, ...]:
        """Return the immutable sequence of configured child exporters."""
        return self._exporters

    def export(self, sample: Sample) -> None:
        """Export sample to all child exporters in order.

        Args:
            sample: The collected metric sample to export.

        Raises:
            ExportError: If one or more child exporters raised an Exception.
        """
        failures: list[tuple[SampleExporter, Exception]] = []

        for child in self._exporters:
            try:
                child.export(sample)
            except Exception as exc:
                # Documented catch-all for consumer isolation: a broken exporter (such as
                # network drop in OpenTelemetry or a database issue in DetectionStep) must
                # not starve other exporters. Never catches BaseException (KeyboardInterrupt,
                # SystemExit propagate immediately). Recorded for Prompt D10 standards audit.
                failures.append((child, exc))

        if failures:
            error_details = "; ".join(
                f"{child.__class__.__name__}: {type(exc).__name__}: {exc}"
                for child, exc in failures
            )
            msg = (
                f"Export failed for {len(failures)} of {len(self._exporters)} exporters: "
                f"{error_details}"
            )
            first_failure = failures[0][1]
            raise ExportError(msg) from first_failure
