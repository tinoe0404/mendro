"""Tests for OtelSampleExporter."""

from __future__ import annotations

import subprocess
import sys

import pytest
from hypothesis import given
from hypothesis import settings as h_settings
from hypothesis import strategies as st
from opentelemetry import metrics
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from mendro.collector.fakes import make_sample
from mendro.collector.otel import METRIC_SPECS, OtelSampleExporter
from mendro.collector.ports import ExportError, SampleExporter
from mendro.models.core import Sample

# ---------------------------------------------------------------------------
# Protocol & Values Tests
# ---------------------------------------------------------------------------


class TestProtocolAndValues:
    def test_implements_sample_exporter_protocol(self) -> None:
        exporter = OtelSampleExporter()
        assert isinstance(exporter, SampleExporter)
        exporter.close()

    def test_empty_before_first_export(self) -> None:
        exporter = OtelSampleExporter()
        assert exporter.latest_values() == {}
        exporter.close()

    def test_export_values_and_units_mapping(self) -> None:
        exporter = OtelSampleExporter()
        sample = make_sample(
            cpu_pct=50.0,
            ram_pct=25.0,
            disk_pct=75.0,
            disk_growth_pct_per_min=-1.5,
            net_kbps=1000.0,
        )
        exporter.export(sample)

        expected = {
            "system.cpu.utilization": 0.5,
            "system.memory.utilization": 0.25,
            "system.filesystem.utilization": 0.75,
            "mendro.disk.growth": -1.5,
            "mendro.network.throughput": 1000.0,
        }
        latest = exporter.latest_values()
        assert latest == expected

        # Assert table in module and expected dict agree on names
        spec_names = {s.name for s in METRIC_SPECS}
        assert spec_names == set(expected.keys())
        exporter.close()

    def test_latest_wins_on_multiple_exports(self) -> None:
        exporter = OtelSampleExporter()
        s1 = make_sample(cpu_pct=10.0, ram_pct=20.0, disk_pct=30.0, net_kbps=100.0)
        s2 = make_sample(cpu_pct=80.0, ram_pct=90.0, disk_pct=95.0, net_kbps=5000.0)

        exporter.export(s1)
        exporter.export(s2)

        latest = exporter.latest_values()
        assert latest["system.cpu.utilization"] == 0.8
        assert latest["system.memory.utilization"] == 0.9
        assert latest["system.filesystem.utilization"] == 0.95
        assert latest["mendro.network.throughput"] == 5000.0
        exporter.close()


# ---------------------------------------------------------------------------
# Isolation & No Network Tests
# ---------------------------------------------------------------------------


class TestIsolationAndNoNetwork:
    def test_instances_are_isolated(self) -> None:
        exporter1 = OtelSampleExporter()
        exporter2 = OtelSampleExporter()

        s1 = make_sample(cpu_pct=20.0)
        s2 = make_sample(cpu_pct=80.0)

        exporter1.export(s1)
        exporter2.export(s2)

        assert exporter1.latest_values()["system.cpu.utilization"] == 0.2
        assert exporter2.latest_values()["system.cpu.utilization"] == 0.8

        exporter1.close()
        exporter2.close()

    def test_global_meter_provider_untouched(self) -> None:
        # Before creating exporter, global is DefaultMeterProvider (noop)
        global_before = metrics.get_meter_provider()

        exporter = OtelSampleExporter()
        exporter.export(make_sample())

        global_after = metrics.get_meter_provider()
        assert global_before is global_after
        # The global provider is NOT our exporter's private provider
        assert global_after is not exporter._provider
        exporter.close()

    def test_exactly_one_in_memory_reader(self) -> None:
        exporter = OtelSampleExporter()
        # The provider has exactly one reader and it is InMemoryMetricReader
        readers = exporter._provider._metric_readers
        assert len(readers) == 1
        assert isinstance(readers[0], InMemoryMetricReader)
        exporter.close()

    def test_no_network_exporter_imported(self) -> None:
        # Run clean subprocess to verify importing otel module imports no opentelemetry.exporter.*
        import os
        from pathlib import Path

        src_dir = str(Path(__file__).resolve().parents[2] / "src")
        env = dict(os.environ)
        env["PYTHONPATH"] = src_dir

        script = (
            "import sys; import mendro.collector.otel; "
            "network = [m for m in sys.modules if m.startswith('opentelemetry.exporter.')]; "
            "assert not network, f'Network exporter imported: {network}'"
        )
        cmd = [sys.executable, "-c", script]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)
        assert result.returncode == 0, f"Subprocess failed:\n{result.stderr}"


# ---------------------------------------------------------------------------
# Lifecycle, Context Manager & Error Translation Tests
# ---------------------------------------------------------------------------


class TestLifecycleAndErrors:
    def test_close_is_idempotent(self) -> None:
        exporter = OtelSampleExporter()
        exporter.close()
        exporter.close()  # No error

    def test_methods_raise_export_error_after_close(self) -> None:
        exporter = OtelSampleExporter()
        exporter.close()

        with pytest.raises(ExportError, match="closed"):
            exporter.export(make_sample())

        with pytest.raises(ExportError, match="closed"):
            exporter.latest_values()

    def test_context_manager_closes_on_exit(self) -> None:
        with OtelSampleExporter() as exporter:
            exporter.export(make_sample())
            assert "system.cpu.utilization" in exporter.latest_values()

        with pytest.raises(ExportError, match="closed"):
            exporter.export(make_sample())

    def test_context_manager_closes_after_exception(self) -> None:
        exporter_ref = None
        with (
            pytest.raises(ValueError, match="deliberate failure"),
            OtelSampleExporter() as exporter,
        ):
            exporter_ref = exporter
            raise ValueError("deliberate failure")

        assert exporter_ref is not None
        with pytest.raises(ExportError, match="closed"):
            exporter_ref.export(make_sample())

    def test_gauge_failure_wraps_in_export_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        exporter = OtelSampleExporter()
        gauge = exporter._gauges["system.cpu.utilization"]

        def failing_set(_val: float) -> None:
            raise RuntimeError("gauge hardware failure")

        monkeypatch.setattr(gauge, "set", failing_set)
        with pytest.raises(ExportError) as exc_info:
            exporter.export(make_sample())

        assert isinstance(exc_info.value.__cause__, RuntimeError)
        exporter.close()

    def test_latest_values_failure_wraps_in_export_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        exporter = OtelSampleExporter()

        def failing_get() -> None:
            raise RuntimeError("in-memory collection failed")

        monkeypatch.setattr(exporter._reader, "get_metrics_data", failing_get)
        with pytest.raises(ExportError) as exc_info:
            exporter.latest_values()

        assert isinstance(exc_info.value.__cause__, RuntimeError)
        exporter.close()

    def test_shutdown_failure_wraps_in_export_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        exporter = OtelSampleExporter()

        def failing_shutdown() -> None:
            raise RuntimeError("shutdown failed")

        monkeypatch.setattr(exporter._provider, "shutdown", failing_shutdown)
        with pytest.raises(ExportError) as exc_info:
            exporter.close()

        assert isinstance(exc_info.value.__cause__, RuntimeError)


# ---------------------------------------------------------------------------
# Hypothesis Property Test
# ---------------------------------------------------------------------------


class TestPropertyBased:
    @h_settings(derandomize=True, deadline=None)
    @given(
        cpu=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        ram=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        disk=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        growth=st.floats(
            min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False
        ),
        net=st.floats(min_value=0.0, max_value=1e8, allow_nan=False, allow_infinity=False),
        incident=st.booleans(),
        llm=st.booleans(),
    )
    def test_property_valid_sample_export(
        self,
        cpu: float,
        ram: float,
        disk: float,
        growth: float,
        net: float,
        incident: bool,
        llm: bool,
    ) -> None:
        sample = Sample(
            timestamp=1000.0,
            cpu_pct=cpu,
            ram_pct=ram,
            disk_pct=disk,
            disk_growth_pct_per_min=growth,
            net_kbps=net,
            during_incident=incident,
            llm_running=llm,
        )
        with OtelSampleExporter() as exporter:
            exporter.export(sample)
            vals = exporter.latest_values()
            assert len(vals) == 5
            for v in vals.values():
                assert isinstance(v, float)
                assert -1e12 < v < 1e12

            assert 0.0 <= vals["system.cpu.utilization"] <= 1.0
            assert 0.0 <= vals["system.memory.utilization"] <= 1.0
            assert 0.0 <= vals["system.filesystem.utilization"] <= 1.0
