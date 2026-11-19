"""Tests for PsutilReader adapter and OwnUsageSource protocol."""

from __future__ import annotations

import math
import subprocess
import sys
import time
from typing import Any

import pytest
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from mendro.collector.own_processes import OwnProcessSet, OwnUsage
from mendro.collector.ports import RawReader, RawReading, ReadError
from mendro.collector.reader import LOOPBACK_INTERFACES, OwnUsageSource, PsutilReader

from .fake_psutil import (
    Error as PsutilError,
)
from .fake_psutil import (
    FakeDiskUsage,
    FakeNetIOCounters,
    FakePsutil,
    FakeVirtualMemory,
)

# ---------------------------------------------------------------------------
# Test Double: FakeOwnUsageSource
# ---------------------------------------------------------------------------


class FakeOwnUsageSource:
    """Scriptable test double implementing OwnUsageSource."""

    def __init__(self, usage: OwnUsage | None = None) -> None:
        self.usage: OwnUsage = (
            usage
            if usage is not None
            else OwnUsage(
                cpu_core_pct=0.0,
                rss_bytes=0,
                process_count=1,
                failed_count=0,
            )
        )
        self.prime_calls: int = 0
        self.measure_calls: int = 0

    def prime(self) -> None:
        self.prime_calls += 1

    def measure(self) -> OwnUsage:
        self.measure_calls += 1
        return self.usage


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_test_reader(
    disk_path: str = "/",
    own_usage: OwnUsage | None = None,
    psutil_fake: FakePsutil | None = None,
) -> tuple[PsutilReader, FakePsutil, FakeOwnUsageSource]:
    """Helper to instantiate PsutilReader wired to fake psutil and own usage source."""
    fake = psutil_fake if psutil_fake is not None else FakePsutil()
    own = FakeOwnUsageSource(usage=own_usage)
    reader = PsutilReader(disk_path=disk_path, own=own, psutil_module=fake)
    return reader, fake, own


# ---------------------------------------------------------------------------
# Arithmetic & Exact Formulas
# ---------------------------------------------------------------------------


class TestPsutilReaderArithmetic:
    def test_loopback_interfaces_constant(self) -> None:
        assert frozenset({"lo", "lo0"}) == LOOPBACK_INTERFACES

    def test_exact_arithmetic(self) -> None:
        # CPU: system 50% on 4 cores -> 200 core-percent.
        # Own: 100 core-pct -> (200 - 100) / 4 = 25.0%
        # RAM: total 16 GiB, avail 8 GiB -> used 8 GiB.
        # Own rss 1 GiB -> (8 - 1) / 16 * 100 = 43.75%
        # Disk: used 30, free 70 -> 30 / (30 + 70) * 100 = 30.0%
        # Net: en0 (1000 + 2000 = 3000), lo0 (5000 + 5000 excluded) -> 3000
        gib = 1024 * 1024 * 1024
        fake = FakePsutil(
            system_cpu_values=[50.0],
            cpu_count=4,
            virtual_memory=FakeVirtualMemory(total=16 * gib, available=8 * gib),
            disk_usage=FakeDiskUsage(used=30 * gib, free=70 * gib, total=100 * gib),
            net_io_counters={
                "en0": FakeNetIOCounters(bytes_sent=1000, bytes_recv=2000),
                "lo0": FakeNetIOCounters(bytes_sent=5000, bytes_recv=5000),
            },
        )
        own_usage = OwnUsage(
            cpu_core_pct=100.0,
            rss_bytes=1 * gib,
            process_count=2,
            failed_count=0,
        )
        reader, _, _ = make_test_reader(disk_path="/data", own_usage=own_usage, psutil_fake=fake)

        reading = reader.read()
        assert isinstance(reading, RawReading)
        assert reading.cpu_pct == 25.0
        assert reading.ram_pct == 43.75
        assert reading.disk_pct == 30.0
        assert reading.net_bytes_total == 3000

    def test_clamping_behavior(self) -> None:
        # Own CPU > busy -> clamps to 0.0
        # Own RSS > used -> clamps to 0.0
        # System CPU over 100 -> clamps to 100.0
        gib = 1024 * 1024 * 1024
        fake = FakePsutil(
            system_cpu_values=[105.0],
            cpu_count=2,
            virtual_memory=FakeVirtualMemory(total=8 * gib, available=6 * gib),  # used = 2 GiB
            disk_usage=FakeDiskUsage(used=10 * gib, free=90 * gib),
        )
        own_usage = OwnUsage(
            cpu_core_pct=300.0,  # exceeds busy (210.0) -> clamps to 0.0
            rss_bytes=5 * gib,  # exceeds used (2 GiB) -> clamps to 0.0
            process_count=1,
            failed_count=0,
        )
        reader, _, _ = make_test_reader(own_usage=own_usage, psutil_fake=fake)
        reading = reader.read()
        assert reading.cpu_pct == 0.0
        assert reading.ram_pct == 0.0

        # System CPU over 100 with zero own load clamps to 100.0
        fake2 = FakePsutil(
            system_cpu_values=[100.5],
            cpu_count=1,
        )
        reader2, _, _ = make_test_reader(psutil_fake=fake2)
        assert reader2.read().cpu_pct == 100.0

    def test_network_aggregation_and_loopback_exclusion(self) -> None:
        # Multiple non-loopback NICs summed; loopback excluded
        fake = FakePsutil(
            net_io_counters={
                "en0": FakeNetIOCounters(bytes_sent=1000, bytes_recv=2000),
                "eth0": FakeNetIOCounters(bytes_sent=3000, bytes_recv=4000),
                "lo": FakeNetIOCounters(bytes_sent=9999, bytes_recv=9999),
                "lo0": FakeNetIOCounters(bytes_sent=8888, bytes_recv=8888),
            }
        )
        reader, _, _ = make_test_reader(psutil_fake=fake)
        reading = reader.read()
        assert reading.net_bytes_total == (1000 + 2000) + (3000 + 4000)

    def test_network_only_loopback_returns_zero(self) -> None:
        fake = FakePsutil(
            net_io_counters={
                "lo0": FakeNetIOCounters(bytes_sent=5000, bytes_recv=5000),
            }
        )
        reader, _, _ = make_test_reader(psutil_fake=fake)
        assert reader.read().net_bytes_total == 0

    def test_network_lower_counter_returned_as_is(self) -> None:
        # RateCalculator handles restarts/decreases; reader just truthfully reports cumulative
        fake = FakePsutil(
            net_io_counters={
                "en0": FakeNetIOCounters(bytes_sent=100, bytes_recv=200),
            }
        )
        reader, _, _ = make_test_reader(psutil_fake=fake)
        assert reader.read().net_bytes_total == 300


# ---------------------------------------------------------------------------
# Error Handling (Never Fabricates Numbers)
# ---------------------------------------------------------------------------


class TestPsutilReaderErrorHandling:
    @pytest.mark.parametrize(
        ("fault_call", "exc"),
        [
            ("cpu_percent", PsutilError("cpu read failed")),
            ("cpu_percent", OSError("I/O error reading cpu")),
            ("cpu_count", PsutilError("cpu count failed")),
            ("virtual_memory", PsutilError("memory read failed")),
            ("virtual_memory", OSError("memory sysctl failed")),
            ("disk_usage", PsutilError("disk stat failed")),
            ("disk_usage", FileNotFoundError("disk path not found")),
            ("disk_usage", PermissionError("disk access denied")),
            ("net_io_counters", PsutilError("network counters failed")),
            ("net_io_counters", OSError("network socket error")),
        ],
    )
    def test_psutil_and_os_errors_become_read_error_with_cause(
        self, fault_call: str, exc: Exception
    ) -> None:
        fake = FakePsutil()
        fake._raise_on[fault_call] = exc
        reader, _, _ = make_test_reader(psutil_fake=fake)

        with pytest.raises(ReadError) as exc_info:
            reader.read()

        assert exc_info.value.__cause__ is exc

    @pytest.mark.parametrize("bad_cpu_count", [None, 0, -1])
    def test_invalid_cpu_count_raises_read_error(self, bad_cpu_count: int | None) -> None:
        fake = FakePsutil(cpu_count=bad_cpu_count)
        reader, _, _ = make_test_reader(psutil_fake=fake)
        with pytest.raises(ReadError, match="invalid CPU count"):
            reader.read()

    @pytest.mark.parametrize("bad_total", [0, -100])
    def test_invalid_virtual_memory_total_raises_read_error(self, bad_total: int) -> None:
        fake = FakePsutil(virtual_memory=FakeVirtualMemory(total=bad_total))
        reader, _, _ = make_test_reader(psutil_fake=fake)
        with pytest.raises(ReadError, match="virtual memory total"):
            reader.read()

    def test_invalid_disk_usage_total_raises_read_error(self) -> None:
        fake = FakePsutil(disk_usage=FakeDiskUsage(used=0, free=0, total=0))
        reader, _, _ = make_test_reader(psutil_fake=fake)
        with pytest.raises(ReadError, match="disk capacity"):
            reader.read()

    @pytest.mark.parametrize("bad_cpu", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_cpu_raises_read_error(self, bad_cpu: float) -> None:
        fake = FakePsutil(system_cpu_values=[bad_cpu])
        reader, _, _ = make_test_reader(psutil_fake=fake)
        with pytest.raises(ReadError, match="finite"):
            reader.read()

    def test_own_measure_failure_propagates_unaltered(self) -> None:
        """If own.measure() raises an unexpected error, it propagates as a bug."""

        class BuggyOwnSource(FakeOwnUsageSource):
            def measure(self) -> OwnUsage:
                raise RuntimeError("unexpected internal crash")

        reader = PsutilReader(disk_path="/", own=BuggyOwnSource(), psutil_module=FakePsutil())
        with pytest.raises(RuntimeError, match="unexpected internal crash"):
            reader.read()


# ---------------------------------------------------------------------------
# Priming & Lifecycle
# ---------------------------------------------------------------------------


class TestPsutilReaderLifecycle:
    def test_prime_calls_cpu_percent_and_own_prime(self) -> None:
        fake = FakePsutil()
        reader, _, own = make_test_reader(psutil_fake=fake)

        assert fake.cpu_percent_calls == 0
        assert own.prime_calls == 0

        reader.prime()

        assert fake.cpu_percent_calls == 1
        assert own.prime_calls == 1

    def test_read_never_calls_prime(self) -> None:
        fake = FakePsutil()
        reader, _, own = make_test_reader(psutil_fake=fake)
        reader.read()
        assert own.prime_calls == 0

    def test_prime_re_raises_psutil_error_as_read_error(self) -> None:
        fake = FakePsutil()
        err = PsutilError("prime failed")
        fake._raise_on["cpu_percent"] = err
        reader, _, _ = make_test_reader(psutil_fake=fake)

        with pytest.raises(ReadError) as exc_info:
            reader.prime()
        assert exc_info.value.__cause__ is err

    def test_last_own_usage_tracking(self) -> None:
        own_usage = OwnUsage(
            cpu_core_pct=42.0,
            rss_bytes=1000,
            process_count=1,
            failed_count=0,
        )
        reader, _, own = make_test_reader(own_usage=own_usage)

        # Before read, property is None
        initial_usage = reader.last_own_usage
        assert initial_usage is None

        # After read, property is updated and measure was called exactly once
        reader.read()
        assert own.measure_calls == 1
        assert reader.last_own_usage == own_usage

        # Second read updates again
        reader.read()
        assert own.measure_calls == 2


# ---------------------------------------------------------------------------
# Constructor Validation & Zero-IO
# ---------------------------------------------------------------------------


class TestPsutilReaderValidation:
    @pytest.mark.parametrize("bad_path", ["", "   ", "\t\n"])
    def test_blank_disk_path_raises_value_error(self, bad_path: str) -> None:
        fake = FakePsutil()
        own = FakeOwnUsageSource()
        with pytest.raises(ValueError, match="blank or empty"):
            PsutilReader(disk_path=bad_path, own=own, psutil_module=fake)

    def test_init_does_no_io(self) -> None:
        fake = FakePsutil()
        own = FakeOwnUsageSource()
        reader = PsutilReader(disk_path="/", own=own, psutil_module=fake)

        assert fake.cpu_percent_calls == 0
        assert fake.cpu_count_calls == 0
        assert fake.virtual_memory_calls == 0
        assert fake.disk_usage_calls == 0
        assert fake.net_io_counters_calls == 0
        assert own.prime_calls == 0
        assert own.measure_calls == 0
        assert reader is not None


# ---------------------------------------------------------------------------
# Protocol Conformance
# ---------------------------------------------------------------------------


class TestPsutilReaderProtocols:
    def test_satisfies_raw_reader_protocol(self) -> None:
        reader, _, _ = make_test_reader()
        assert isinstance(reader, RawReader)

    def test_own_process_set_satisfies_own_usage_source_protocol(self) -> None:
        ops = OwnProcessSet(psutil_module=FakePsutil(), root_pid=1)
        assert isinstance(ops, OwnUsageSource)


# ---------------------------------------------------------------------------
# Property-Based Tests (Hypothesis)
# ---------------------------------------------------------------------------


class TestPsutilReaderProperties:
    @hyp_settings(derandomize=True, deadline=None)
    @given(
        sys_cpu=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        ncpu=st.integers(min_value=1, max_value=256),
        own_cpu=st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
        mem_total=st.integers(min_value=1024 * 1024, max_value=2**40),
        mem_avail_ratio=st.floats(
            min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
        ),
        own_rss=st.integers(min_value=0, max_value=2**40),
        disk_used=st.integers(min_value=1, max_value=10**12),
        disk_free=st.integers(min_value=1, max_value=10**12),
    )
    def test_all_percentages_finite_and_bounded(
        self,
        sys_cpu: float,
        ncpu: int,
        own_cpu: float,
        mem_total: int,
        mem_avail_ratio: float,
        own_rss: int,
        disk_used: int,
        disk_free: int,
    ) -> None:
        mem_available = int(mem_total * mem_avail_ratio)
        fake = FakePsutil(
            system_cpu_values=[sys_cpu],
            cpu_count=ncpu,
            virtual_memory=FakeVirtualMemory(total=mem_total, available=mem_available),
            disk_usage=FakeDiskUsage(used=disk_used, free=disk_free, total=disk_used + disk_free),
        )
        own = OwnUsage(
            cpu_core_pct=own_cpu,
            rss_bytes=own_rss,
            process_count=1,
            failed_count=0,
        )
        reader, _, _ = make_test_reader(own_usage=own, psutil_fake=fake)
        reading = reader.read()

        assert math.isfinite(reading.cpu_pct)
        assert 0.0 <= reading.cpu_pct <= 100.0
        assert math.isfinite(reading.ram_pct)
        assert 0.0 <= reading.ram_pct <= 100.0
        assert math.isfinite(reading.disk_pct)
        assert 0.0 <= reading.disk_pct <= 100.0
        assert reading.net_bytes_total >= 0


# ---------------------------------------------------------------------------
# Opt-In Live Tests (Skipped by default)
# ---------------------------------------------------------------------------


@pytest.mark.live
class TestLivePsutilReader:
    def test_live_read_only_smoke(self) -> None:
        """Real PsutilReader on real system reads valid bounded metrics."""
        import psutil

        ops = OwnProcessSet(psutil_module=psutil)
        reader = PsutilReader(disk_path="/", own=ops, psutil_module=psutil)

        reader.prime()
        reading = reader.read()

        assert 0.0 <= reading.cpu_pct <= 100.0
        assert 0.0 <= reading.ram_pct <= 100.0
        assert 0.0 <= reading.disk_pct <= 100.0
        assert reading.net_bytes_total >= 0
        assert reader.last_own_usage is not None
        assert reader.last_own_usage.process_count >= 1

    def test_live_own_load_detection(self) -> None:
        """Start a busy child loop and verify reader.last_own_usage sees high CPU."""
        import psutil

        ops = OwnProcessSet(psutil_module=psutil)
        reader = PsutilReader(disk_path="/", own=ops, psutil_module=psutil)

        proc = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        try:
            reader.prime()
            time.sleep(1.0)
            reader.read()
            assert reader.last_own_usage is not None
            assert reader.last_own_usage.cpu_core_pct > 50.0
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

    def test_live_own_load_exclusion_acceptance(self) -> None:
        """Section 14 item 3: Child busy loop inflates raw system CPU but not stored reading."""
        import psutil

        class _PsutilCpuProxy:
            """Delegates all attributes to psutil while recording system cpu_percent calls."""

            def __init__(self, target: Any) -> None:
                self._target = target
                self.recorded_cpu_percent: list[float] = []

            def cpu_percent(self, *args: Any, **kwargs: Any) -> float:
                val = float(self._target.cpu_percent(*args, **kwargs))
                self.recorded_cpu_percent.append(val)
                return val

            def __getattr__(self, name: str) -> Any:
                return getattr(self._target, name)

        proxy = _PsutilCpuProxy(psutil)
        ops = OwnProcessSet(psutil_module=proxy)
        reader = PsutilReader(disk_path="/", own=ops, psutil_module=proxy)

        proc = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        try:
            reader.prime()
            time.sleep(1.0)
            reading = reader.read()

            assert reader.last_own_usage is not None
            own = reader.last_own_usage
            assert own.cpu_core_pct > 50.0

            assert len(proxy.recorded_cpu_percent) >= 2
            recorded_system_pct = proxy.recorded_cpu_percent[-1]
            ncpu = psutil.cpu_count(logical=True)
            assert ncpu is not None and ncpu >= 1

            expected_raw = (recorded_system_pct * ncpu - own.cpu_core_pct) / ncpu
            expected_clamped = max(0.0, min(100.0, expected_raw))
            assert abs(reading.cpu_pct - expected_clamped) < 1e-6

            if expected_clamped > 0.0:
                assert reading.cpu_pct < recorded_system_pct
                assert abs(recorded_system_pct - reading.cpu_pct - (own.cpu_core_pct / ncpu)) < 1e-6
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
