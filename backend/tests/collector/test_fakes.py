"""Tests for collector fakes and protocol satisfaction."""

import pytest

from mendro.collector.fakes import (
    FakeFlags,
    FakeReader,
    InMemorySampleStore,
    RecordingExporter,
    make_reading,
)
from mendro.collector.ports import (
    FlagProvider,
    RawReader,
    RawReading,
    ReadError,
    SampleExporter,
    SampleStore,
)
from mendro.models.core import Sample


def _sample(ts: float = 100.0) -> Sample:
    return Sample(
        timestamp=ts,
        cpu_pct=10.0,
        ram_pct=20.0,
        disk_pct=30.0,
        disk_growth_pct_per_min=0.0,
        net_kbps=100.0,
        during_incident=False,
        llm_running=False,
    )


class TestMakeReading:
    def test_default_reading(self) -> None:
        r = make_reading()
        assert isinstance(r, RawReading)
        assert r.cpu_pct == 10.0
        assert r.ram_pct == 20.0
        assert r.disk_pct == 30.0
        assert r.net_bytes_total == 1000

    def test_override_fields(self) -> None:
        r = make_reading(cpu_pct=50.0, net_bytes_total=9999)
        assert r.cpu_pct == 50.0
        assert r.net_bytes_total == 9999


class TestFakeReader:
    def test_protocol_satisfaction(self) -> None:
        reader = FakeReader([])
        assert isinstance(reader, RawReader)

    def test_ordering_and_call_counts(self) -> None:
        r1 = make_reading(cpu_pct=1.0)
        r2 = make_reading(cpu_pct=2.0)
        reader = FakeReader([r1, r2])

        assert reader.prime_calls == 0
        assert reader.read_calls == 0

        reader.prime()
        assert reader.prime_calls == 1

        assert reader.read() == r1
        assert reader.read_calls == 1

        assert reader.read() == r2
        assert reader.read_calls == 2

    def test_exhaustion_raises_read_error(self) -> None:
        r1 = make_reading()
        reader = FakeReader([r1])
        assert reader.read() == r1
        with pytest.raises(ReadError, match="script exhausted"):
            reader.read()
        assert reader.read_calls == 2

    def test_scripted_errors(self) -> None:
        err = ReadError("device timeout")
        r1 = make_reading()
        reader = FakeReader([err, r1])

        with pytest.raises(ReadError, match="device timeout"):
            reader.read()

        assert reader.read() == r1


class TestFakeFlags:
    def test_protocol_satisfaction(self) -> None:
        flags = FakeFlags()
        assert isinstance(flags, FlagProvider)

    def test_attributes_and_defaults(self) -> None:
        flags = FakeFlags()
        assert flags.during_incident() is False
        assert flags.llm_running() is False

        flags.incident = True
        assert flags.during_incident() is True

        flags.llm = True
        assert flags.llm_running() is True


class TestInMemorySampleStore:
    def test_protocol_satisfaction(self) -> None:
        store = InMemorySampleStore()
        assert isinstance(store, SampleStore)

    def test_records_in_order(self) -> None:
        store = InMemorySampleStore()
        s1 = _sample(100.0)
        s2 = _sample(105.0)
        store.add(s1)
        store.add(s2)
        assert store.samples == [s1, s2]

    def test_fails_on_demand_and_recovers(self) -> None:
        store = InMemorySampleStore()
        s1 = _sample(100.0)
        s2 = _sample(105.0)

        store.fail_next = 2
        with pytest.raises(RuntimeError, match="store down"):
            store.add(s1)
        with pytest.raises(RuntimeError, match="store down"):
            store.add(s1)

        # Recovers on the 3rd call
        store.add(s2)
        assert store.samples == [s2]

    def test_fail_next_bool_flag(self) -> None:
        store = InMemorySampleStore()
        s1 = _sample(100.0)
        store.fail_next = True
        with pytest.raises(RuntimeError, match="store down"):
            store.add(s1)
        store.fail_next = False
        store.add(s1)
        assert store.samples == [s1]


class TestRecordingExporter:
    def test_protocol_satisfaction(self) -> None:
        exporter = RecordingExporter()
        assert isinstance(exporter, SampleExporter)

    def test_records_in_order(self) -> None:
        exporter = RecordingExporter()
        s1 = _sample(100.0)
        s2 = _sample(105.0)
        exporter.export(s1)
        exporter.export(s2)
        assert exporter.samples == [s1, s2]

    def test_fails_on_demand_and_recovers(self) -> None:
        exporter = RecordingExporter()
        s1 = _sample(100.0)
        s2 = _sample(105.0)

        exporter.fail_next = 1
        with pytest.raises(RuntimeError, match="exporter down"):
            exporter.export(s1)

        exporter.export(s2)
        assert exporter.samples == [s2]
