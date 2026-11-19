"""Tests for collector ports, RawReading model, ReadError, protocols, and NullFlags."""

import pytest
from pydantic import ValidationError

from mendro.collector.ports import (
    ExportError,
    FlagProvider,
    NullFlags,
    RawReading,
    ReadError,
)


class TestErrors:
    def test_read_error_is_subclass_of_exception(self) -> None:
        assert issubclass(ReadError, Exception)
        err = ReadError("device unreadable")
        assert str(err) == "device unreadable"

    def test_export_error_is_subclass_of_exception(self) -> None:
        assert issubclass(ExportError, Exception)
        err = ExportError("export failed")
        assert str(err) == "export failed"

    def test_export_error_is_distinct_from_read_error(self) -> None:
        assert ExportError is not ReadError
        assert not issubclass(ExportError, ReadError)
        assert not issubclass(ReadError, ExportError)


class TestRawReading:
    def test_valid_reading(self) -> None:
        reading = RawReading(
            cpu_pct=15.5,
            ram_pct=42.0,
            disk_pct=88.2,
            net_bytes_total=1048576,
        )
        assert reading.cpu_pct == 15.5
        assert reading.ram_pct == 42.0
        assert reading.disk_pct == 88.2
        assert reading.net_bytes_total == 1048576

    def test_boundary_values_accepted(self) -> None:
        low = RawReading(cpu_pct=0.0, ram_pct=0.0, disk_pct=0.0, net_bytes_total=0)
        assert low.cpu_pct == 0.0
        assert low.net_bytes_total == 0

        high = RawReading(cpu_pct=100.0, ram_pct=100.0, disk_pct=100.0, net_bytes_total=100)
        assert high.cpu_pct == 100.0

    @pytest.mark.parametrize("field", ["cpu_pct", "ram_pct", "disk_pct"])
    def test_rejects_nan(self, field: str) -> None:
        data = {"cpu_pct": 10.0, "ram_pct": 20.0, "disk_pct": 30.0, "net_bytes_total": 100}
        data[field] = float("nan")
        with pytest.raises(ValidationError):
            RawReading(**data)

    @pytest.mark.parametrize("field", ["cpu_pct", "ram_pct", "disk_pct"])
    @pytest.mark.parametrize("inf_val", [float("inf"), float("-inf")])
    def test_rejects_inf(self, field: str, inf_val: float) -> None:
        data = {"cpu_pct": 10.0, "ram_pct": 20.0, "disk_pct": 30.0, "net_bytes_total": 100}
        data[field] = inf_val
        with pytest.raises(ValidationError):
            RawReading(**data)

    @pytest.mark.parametrize("field", ["cpu_pct", "ram_pct", "disk_pct"])
    def test_rejects_below_zero(self, field: str) -> None:
        data = {"cpu_pct": 10.0, "ram_pct": 20.0, "disk_pct": 30.0, "net_bytes_total": 100}
        data[field] = -0.1
        with pytest.raises(ValidationError):
            RawReading(**data)

    @pytest.mark.parametrize("field", ["cpu_pct", "ram_pct", "disk_pct"])
    def test_rejects_above_one_hundred(self, field: str) -> None:
        data = {"cpu_pct": 10.0, "ram_pct": 20.0, "disk_pct": 30.0, "net_bytes_total": 100}
        data[field] = 100.1
        with pytest.raises(ValidationError):
            RawReading(**data)

    def test_rejects_negative_net_bytes(self) -> None:
        with pytest.raises(ValidationError):
            RawReading(cpu_pct=10.0, ram_pct=20.0, disk_pct=30.0, net_bytes_total=-1)

    def test_is_frozen(self) -> None:
        reading = RawReading(cpu_pct=10.0, ram_pct=20.0, disk_pct=30.0, net_bytes_total=100)
        with pytest.raises(ValidationError):
            reading.cpu_pct = 50.0  # type: ignore[misc]


class TestNullFlags:
    def test_returns_false_twice(self) -> None:
        flags = NullFlags()
        assert flags.during_incident() is False
        assert flags.during_incident() is False
        assert flags.llm_running() is False
        assert flags.llm_running() is False

    def test_satisfies_flag_provider_protocol(self) -> None:
        flags = NullFlags()
        assert isinstance(flags, FlagProvider)
