"""OpenTelemetry adapter for exporting metric samples as in-memory gauges.

This module is the ONLY module permitted to import OpenTelemetry packages.
It never touches the network: it uses an in-memory metric reader with its own
isolated MeterProvider, avoiding any global state mutations.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType

from opentelemetry.metrics import _Gauge
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader, NumberDataPoint
from opentelemetry.sdk.resources import Resource

from mendro.collector.ports import ExportError, SampleExporter
from mendro.models.core import Sample

__all__ = ["METRIC_SPECS", "MetricSpec", "OtelSampleExporter"]


@dataclass(frozen=True)
class MetricSpec:
    """Specification for an OpenTelemetry metric gauge instrument."""

    name: str
    unit: str
    description: str
    extract: Callable[[Sample], float]


# Single module-level definition table for metric instruments.
# Operational flags (during_incident, llm_running) are deliberately not exported (YAGNI).
METRIC_SPECS: tuple[MetricSpec, ...] = (
    MetricSpec(
        name="system.cpu.utilization",
        unit="1",
        description="System CPU utilization ratio (0.0 to 1.0)",
        extract=lambda s: s.cpu_pct / 100.0,
    ),
    MetricSpec(
        name="system.memory.utilization",
        unit="1",
        description="System memory utilization ratio (0.0 to 1.0)",
        extract=lambda s: s.ram_pct / 100.0,
    ),
    MetricSpec(
        name="system.filesystem.utilization",
        unit="1",
        description="Monitored filesystem space utilization ratio (0.0 to 1.0)",
        extract=lambda s: s.disk_pct / 100.0,
    ),
    MetricSpec(
        name="mendro.disk.growth",
        unit="%/min",
        description="Disk usage growth rate in percentage points per minute (signed)",
        extract=lambda s: s.disk_growth_pct_per_min,
    ),
    MetricSpec(
        name="mendro.network.throughput",
        unit="kbit/s",
        description="Host network throughput across non-loopback interfaces in kbps",
        extract=lambda s: s.net_kbps,
    ),
)


class OtelSampleExporter(SampleExporter):
    """Exports metric samples as OpenTelemetry gauges using an isolated in-memory reader.

    The Sample timestamp is not passed to OpenTelemetry; the SDK stamps its own
    recording time when gauge values are updated.
    """

    def __init__(self, service_name: str = "mendro-agent") -> None:
        """Initialize OtelSampleExporter with an isolated MeterProvider.

        Args:
            service_name: Service name attribute assigned to the resource.
        """
        self._closed: bool = False
        self._reader: InMemoryMetricReader = InMemoryMetricReader()
        resource = Resource.create({"service.name": service_name})
        self._provider: MeterProvider = MeterProvider(
            resource=resource,
            metric_readers=[self._reader],
        )

        meter = self._provider.get_meter("mendro.collector")
        self._gauges: dict[str, _Gauge] = {}
        for spec in METRIC_SPECS:
            self._gauges[spec.name] = meter.create_gauge(
                name=spec.name,
                unit=spec.unit,
                description=spec.description,
            )

    def export(self, sample: Sample) -> None:
        """Record all five gauge metrics for the given sample.

        The Sample timestamp is not passed to OpenTelemetry; the SDK stamps its own time.

        Args:
            sample: The frozen metric sample to record.

        Raises:
            ExportError: If the exporter is closed or recording fails.
        """
        if self._closed:
            raise ExportError("exporter is closed")

        try:
            for spec in METRIC_SPECS:
                val = spec.extract(sample)
                self._gauges[spec.name].set(val)
        except Exception as exc:
            # Catch Exception ONLY at this adapter boundary to translate third-party errors once
            raise ExportError(f"Failed to export metric sample to OpenTelemetry: {exc}") from exc

    def latest_values(self) -> dict[str, float]:
        """Collect the latest recorded value of each metric from the in-memory reader.

        Returns:
            dict[str, float]: Mapping of metric name to float value. Returns empty dict
                if no samples have been exported yet.

        Raises:
            ExportError: If the exporter is closed or collection fails.
        """
        if self._closed:
            raise ExportError("exporter is closed")

        try:
            data = self._reader.get_metrics_data()
            if data is None:
                return {}

            result: dict[str, float] = {}
            for rm in data.resource_metrics:
                for sm in rm.scope_metrics:
                    for metric in sm.metrics:
                        if hasattr(metric.data, "data_points") and metric.data.data_points:
                            dp = metric.data.data_points[-1]
                            if isinstance(dp, NumberDataPoint):
                                result[metric.name] = float(dp.value)
            return result
        except Exception as exc:
            # Catch Exception ONLY at this adapter boundary to translate third-party errors once
            raise ExportError(f"Failed to read metric values from OpenTelemetry: {exc}") from exc

    def close(self) -> None:
        """Shut down the isolated OpenTelemetry MeterProvider idempotently.

        Raises:
            ExportError: If shutting down the MeterProvider fails.
        """
        if not self._closed:
            self._closed = True
            try:
                self._provider.shutdown()
            except Exception as exc:
                # Catch Exception ONLY at this adapter boundary to translate third-party errors once
                msg = f"Error shutting down OpenTelemetry MeterProvider: {exc}"
                raise ExportError(msg) from exc

    def __enter__(self) -> OtelSampleExporter:
        """Enter context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Exit context manager, closing the exporter."""
        self.close()
