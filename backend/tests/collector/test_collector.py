"""Tests for the Collector assembly."""

from __future__ import annotations

import time

import pytest
from hypothesis import given
from hypothesis import settings as h_settings
from hypothesis import strategies as st

from mendro.collector.collector import Collector
from mendro.collector.fakes import (
    FakeFlags,
    FakeReader,
    make_reading,
)
from mendro.collector.own_processes import OwnProcessSet
from mendro.collector.ports import RawReading, ReadError
from mendro.collector.rates import DiskGrowthTracker, RateCalculator
from mendro.collector.reader import PsutilReader
from mendro.config.settings import CollectorSettings
from mendro.models.clock import FakeClock, SystemClock

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_collector(
    readings: list[RawReading | ReadError] | None = None,
    start_time: float = 1000.0,
    incident: bool = False,
    llm: bool = False,
    growth_window_s: float = 60.0,
) -> tuple[Collector, FakeReader, FakeClock, FakeFlags]:
    """Build a Collector with fakes for testing."""
    reader = FakeReader(readings or [])
    clock = FakeClock(start_time)
    flags = FakeFlags(incident=incident, llm=llm)
    growth = DiskGrowthTracker(window_s=growth_window_s)
    rates = RateCalculator()
    collector = Collector(reader=reader, clock=clock, flags=flags, growth=growth, rates=rates)
    return collector, reader, clock, flags


# ---------------------------------------------------------------------------
# warm_up lifecycle
# ---------------------------------------------------------------------------


class TestWarmUp:
    def test_warmed_up_starts_false(self) -> None:
        collector, _, _, _ = _make_collector()
        assert collector.warmed_up is False

    def test_warm_up_primes_reader(self) -> None:
        # warm_up needs one reading for baseline seeding
        r = make_reading(disk_pct=30.0, net_bytes_total=1000)
        collector, reader, _, _ = _make_collector(readings=[r])

        collector.warm_up()
        assert reader.prime_calls == 1
        assert reader.read_calls == 1
        assert collector.warmed_up is True

    def test_warm_up_seeds_baselines(self) -> None:
        """After warm_up, the first collect() returns a valid sample."""
        r_seed = make_reading(disk_pct=30.0, net_bytes_total=1000)
        r1 = make_reading(cpu_pct=15.0, ram_pct=25.0, disk_pct=35.0, net_bytes_total=2250)
        collector, reader, clock, _ = _make_collector(readings=[r_seed, r1], start_time=1000.0)

        collector.warm_up()
        clock.advance(10.0)  # 10 seconds later

        sample = collector.collect()
        # Net: (2250 - 1000) * 8 / 1000 / 10 = 1.0 kbps
        assert sample.net_kbps == 1.0
        # Growth: only 2 points (seed + this read), < min_points(3) → 0.0
        assert sample.disk_growth_pct_per_min == 0.0

    def test_warm_up_again_resets_calculators(self) -> None:
        """Calling warm_up() again re-primes and resets calculators."""
        r1 = make_reading(net_bytes_total=1000)
        r2 = make_reading(net_bytes_total=5000)
        r_seed2 = make_reading(net_bytes_total=100)
        r3 = make_reading(net_bytes_total=900)

        collector, reader, clock, _ = _make_collector(
            readings=[r1, r2, r_seed2, r3], start_time=1000.0
        )

        # First warm-up and a collect
        collector.warm_up()
        clock.advance(10.0)
        s1 = collector.collect()  # noqa: F841

        # Second warm-up resets baselines
        clock.advance(5.0)
        collector.warm_up()  # re-primes, re-seeds with r_seed2
        clock.advance(10.0)
        s2 = collector.collect()
        # Net: (900 - 100) * 8 / 1000 / 10 = 0.64 kbps
        assert s2.net_kbps == pytest.approx(0.64)
        assert reader.prime_calls == 2

    def test_warm_up_read_error_leaves_not_warmed(self) -> None:
        err = ReadError("disk on fire")
        collector, _, _, _ = _make_collector(readings=[err])
        with pytest.raises(ReadError, match="disk on fire"):
            collector.warm_up()
        assert collector.warmed_up is False


# ---------------------------------------------------------------------------
# collect before warm_up
# ---------------------------------------------------------------------------


class TestCollectBeforeWarmUp:
    def test_raises_runtime_error(self) -> None:
        collector, _, _, _ = _make_collector()
        with pytest.raises(RuntimeError, match="warm_up"):
            collector.collect()


# ---------------------------------------------------------------------------
# Exact value tests
# ---------------------------------------------------------------------------


class TestExactValues:
    def test_net_kbps_calculation(self) -> None:
        """1,250,000 bytes over 10s = 1000.0 kbps."""
        r_seed = make_reading(net_bytes_total=0)
        r1 = make_reading(net_bytes_total=1_250_000)
        collector, _, clock, _ = _make_collector(readings=[r_seed, r1], start_time=100.0)

        collector.warm_up()
        clock.advance(10.0)
        sample = collector.collect()
        assert sample.net_kbps == 1000.0

    def test_disk_growth_rising(self) -> None:
        """Rising disk at 0.1%/5s → 0.0 until 3 points, then 1.2 %/min."""
        # We need: seed + 3 collects for 4 growth points total (seed + 3 = 4 > min_points=3)
        r_seed = make_reading(disk_pct=50.0, net_bytes_total=0)
        r1 = make_reading(disk_pct=50.1, net_bytes_total=0)
        r2 = make_reading(disk_pct=50.2, net_bytes_total=0)
        r3 = make_reading(disk_pct=50.3, net_bytes_total=0)

        collector, _, clock, _ = _make_collector(readings=[r_seed, r1, r2, r3], start_time=100.0)

        collector.warm_up()  # seed: (100.0, 50.0)

        clock.advance(5.0)
        s1 = collector.collect()  # point 2: (105.0, 50.1) — 2 points < 3
        assert s1.disk_growth_pct_per_min == 0.0

        clock.advance(5.0)
        s2 = collector.collect()  # point 3: (110.0, 50.2) — exactly 3 points
        assert s2.disk_growth_pct_per_min == pytest.approx(1.2, rel=1e-6)

        clock.advance(5.0)
        s3 = collector.collect()  # point 4: (115.0, 50.3) — 4 points
        assert s3.disk_growth_pct_per_min == pytest.approx(1.2, rel=1e-6)

    def test_sample_fields(self) -> None:
        """Check all Sample fields are populated correctly."""
        r_seed = make_reading(net_bytes_total=0)
        r1 = make_reading(cpu_pct=42.0, ram_pct=55.0, disk_pct=70.0, net_bytes_total=125_000)
        collector, _, clock, flags = _make_collector(readings=[r_seed, r1], start_time=1000.0)

        collector.warm_up()
        clock.advance(10.0)
        flags.incident = True
        flags.llm = True

        sample = collector.collect()
        assert sample.timestamp == 1010.0
        assert sample.cpu_pct == 42.0
        assert sample.ram_pct == 55.0
        assert sample.disk_pct == 70.0
        # Net: 125000 * 8 / 1000 / 10 = 100.0 kbps
        assert sample.net_kbps == 100.0
        assert sample.during_incident is True
        assert sample.llm_running is True


# ---------------------------------------------------------------------------
# Flag toggling
# ---------------------------------------------------------------------------


class TestFlagToggling:
    def test_incident_flag_independent(self) -> None:
        r_seed = make_reading(net_bytes_total=0)
        r1 = make_reading(net_bytes_total=0)
        r2 = make_reading(net_bytes_total=0)
        collector, _, clock, flags = _make_collector(readings=[r_seed, r1, r2], start_time=100.0)

        collector.warm_up()
        clock.advance(5.0)

        flags.incident = True
        flags.llm = False
        s1 = collector.collect()
        assert s1.during_incident is True
        assert s1.llm_running is False

        clock.advance(5.0)
        flags.incident = False
        flags.llm = True
        s2 = collector.collect()
        assert s2.during_incident is False
        assert s2.llm_running is True


# ---------------------------------------------------------------------------
# Failure atomicity
# ---------------------------------------------------------------------------


class TestFailureAtomicity:
    def test_read_error_does_not_corrupt_calculators(self) -> None:
        """ReadError mid-sequence: calculator state stays at last good update."""
        r_seed = make_reading(net_bytes_total=1000)
        r1 = make_reading(net_bytes_total=2000)
        err = ReadError("transient failure")
        r2 = make_reading(net_bytes_total=3000)

        collector, _, clock, _ = _make_collector(readings=[r_seed, r1, err, r2], start_time=100.0)

        collector.warm_up()
        clock.advance(10.0)
        s1 = collector.collect()
        # (2000 - 1000) * 8 / 1000 / 10 = 0.8 kbps
        assert s1.net_kbps == pytest.approx(0.8)

        clock.advance(10.0)
        with pytest.raises(ReadError, match="transient failure"):
            collector.collect()

        # After the error, the next read should compute from the last good state
        clock.advance(10.0)
        s3 = collector.collect()
        # (3000 - 2000) * 8 / 1000 / 10 = 0.8 (skipped 10s is absorbed by the actual 20s gap)
        # Actually: timestamp at error was 120, now 130. Rate calc's last_ts=120, last_bytes=2000
        # So (3000-2000)*8/1000/(130-120) = 0.8
        # Wait — clock is at 130 when the read happens, but the error at 120 didn't update state
        # Let me re-check: warm_up at 100 → seed (ts=100, bytes=1000)
        # collect at 110 → read r1 → ts=110 → rate update (110, 2000) → 0.8
        # collect at 120 → read err → ReadError propagates, no state touched
        # collect at 130 → read r2 → ts=130 → rate update (130, 3000)
        #   delta_bytes = 3000-2000=1000, delta_s = 130-110=20
        #   rate = 1000*8/1000/20 = 0.4 kbps
        assert s3.net_kbps == pytest.approx(0.4)


# ---------------------------------------------------------------------------
# Clock discontinuity
# ---------------------------------------------------------------------------


class TestClockDiscontinuity:
    def test_backwards_clock_resets_rates(self) -> None:
        """When the clock goes backwards, rates return 0.0, then recover."""
        r_seed = make_reading(disk_pct=50.0, net_bytes_total=1000)
        r1 = make_reading(disk_pct=50.1, net_bytes_total=2000)
        r2 = make_reading(disk_pct=50.2, net_bytes_total=3000)
        r3 = make_reading(disk_pct=50.3, net_bytes_total=4000)

        collector, _, clock, _ = _make_collector(readings=[r_seed, r1, r2, r3], start_time=1000.0)

        collector.warm_up()

        clock.advance(10.0)
        s1 = collector.collect()
        assert s1.net_kbps == pytest.approx(0.8)

        # Clock goes backwards
        clock.set(900.0)
        s2 = collector.collect()
        assert s2.net_kbps == 0.0
        assert s2.disk_growth_pct_per_min == 0.0

        # Recovery
        clock.set(910.0)
        s3 = collector.collect()
        # Rate calc re-baselines: (4000-3000)*8/1000/10 = 0.8 kbps
        assert s3.net_kbps == pytest.approx(0.8)


# ---------------------------------------------------------------------------
# Flag provider exception
# ---------------------------------------------------------------------------


class TestFlagProviderException:
    def test_flag_exception_propagates(self) -> None:
        """If the flag provider raises, the error propagates."""

        class FailingFlags:
            def during_incident(self) -> bool:
                raise RuntimeError("flag service down")

            def llm_running(self) -> bool:
                return False

        r_seed = make_reading(net_bytes_total=0)
        r1 = make_reading(net_bytes_total=0)
        reader = FakeReader([r_seed, r1])
        clock = FakeClock(100.0)
        failing_flags = FailingFlags()
        growth = DiskGrowthTracker(window_s=60.0)
        rates = RateCalculator()
        collector = Collector(
            reader=reader, clock=clock, flags=failing_flags, growth=growth, rates=rates
        )

        collector.warm_up()
        clock.advance(5.0)
        with pytest.raises(RuntimeError, match="flag service down"):
            collector.collect()


# ---------------------------------------------------------------------------
# from_settings
# ---------------------------------------------------------------------------


class TestFromSettings:
    def test_default_settings(self) -> None:
        """from_settings uses growth_window_s and NullFlags when flags=None."""
        settings = CollectorSettings()
        reader = FakeReader([make_reading(net_bytes_total=0), make_reading(net_bytes_total=0)])
        clock = FakeClock(100.0)

        collector = Collector.from_settings(settings, reader=reader, clock=clock)

        assert collector.warmed_up is False
        collector.warm_up()
        clock.advance(5.0)
        sample = collector.collect()
        # NullFlags: both False
        assert sample.during_incident is False
        assert sample.llm_running is False

    def test_custom_flags(self) -> None:
        settings = CollectorSettings()
        reader = FakeReader([make_reading(net_bytes_total=0), make_reading(net_bytes_total=0)])
        clock = FakeClock(100.0)
        flags = FakeFlags(incident=True, llm=True)

        collector = Collector.from_settings(settings, reader=reader, clock=clock, flags=flags)

        collector.warm_up()
        clock.advance(5.0)
        sample = collector.collect()
        assert sample.during_incident is True
        assert sample.llm_running is True

    def test_custom_growth_window(self) -> None:
        settings = CollectorSettings(interval_s=2.0, growth_window_s=10.0)
        reader = FakeReader([make_reading(net_bytes_total=0), make_reading(net_bytes_total=0)])
        clock = FakeClock(100.0)

        collector = Collector.from_settings(settings, reader=reader, clock=clock)
        collector.warm_up()
        clock.advance(2.0)
        sample = collector.collect()
        assert sample.disk_growth_pct_per_min == 0.0  # only 2 points, need 3


# ---------------------------------------------------------------------------
# Hypothesis property test
# ---------------------------------------------------------------------------


class TestPropertyBased:
    @h_settings(derandomize=True, deadline=None)
    @given(
        cpu_pcts=st.lists(
            st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
            min_size=3,
            max_size=10,
        ),
        ram_pcts=st.lists(
            st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
            min_size=3,
            max_size=10,
        ),
        disk_pcts=st.lists(
            st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
            min_size=3,
            max_size=10,
        ),
    )
    def test_valid_readings_produce_valid_samples(
        self, cpu_pcts: list[float], ram_pcts: list[float], disk_pcts: list[float]
    ) -> None:
        """Any valid readings + increasing timestamps → valid Samples."""
        n = min(len(cpu_pcts), len(ram_pcts), len(disk_pcts))
        readings: list[RawReading] = []
        for i in range(n):
            readings.append(
                make_reading(
                    cpu_pct=cpu_pcts[i],
                    ram_pct=ram_pcts[i],
                    disk_pct=disk_pcts[i],
                    net_bytes_total=i * 1000,
                )
            )

        # First reading is for the warm-up seed
        reader = FakeReader(readings)
        clock = FakeClock(1000.0)
        flags = FakeFlags()
        growth = DiskGrowthTracker(window_s=60.0)
        rates = RateCalculator()
        collector = Collector(reader=reader, clock=clock, flags=flags, growth=growth, rates=rates)

        collector.warm_up()

        for _i in range(1, n):
            clock.advance(5.0)
            try:
                sample = collector.collect()
            except ReadError:
                break
            assert 0.0 <= sample.cpu_pct <= 100.0
            assert 0.0 <= sample.ram_pct <= 100.0
            assert 0.0 <= sample.disk_pct <= 100.0
            assert sample.net_kbps >= 0.0
            assert sample.during_incident is False
            assert sample.llm_running is False
            assert sample.timestamp > 0.0


# ---------------------------------------------------------------------------
# Integration test: Collector + PsutilReader + OwnProcessSet with fake psutil
# ---------------------------------------------------------------------------


class TestIntegrationWithFakePsutil:
    def test_three_ticks(self) -> None:
        """Collector + PsutilReader + OwnProcessSet with fake psutil, 3 ticks."""
        from tests.collector.fake_psutil import (
            FakeDiskUsage,
            FakeNetIOCounters,
            FakeProcess,
            FakePsutil,
            FakeVirtualMemory,
        )

        root = FakeProcess(pid=1, _cpu_values=[0.0, 0.0, 0.0, 0.0, 0.0], _rss=1024)
        fake_ps = FakePsutil(
            root=root,
            system_cpu_values=[0.0, 50.0, 55.0, 60.0, 65.0],
            cpu_count=4,
            virtual_memory=FakeVirtualMemory(
                total=16 * 1024**3,
                available=8 * 1024**3,
            ),
            disk_usage=FakeDiskUsage(
                used=30 * 1024**3,
                free=70 * 1024**3,
            ),
            net_io_counters={
                "en0": FakeNetIOCounters(bytes_sent=1000, bytes_recv=2000),
                "lo0": FakeNetIOCounters(bytes_sent=5000, bytes_recv=5000),
            },
        )

        own = OwnProcessSet(psutil_module=fake_ps, root_pid=1)
        reader = PsutilReader(disk_path="/", own=own, psutil_module=fake_ps)
        clock = FakeClock(start_time=1000.0)
        flags = FakeFlags()
        growth = DiskGrowthTracker(window_s=60.0)
        rates = RateCalculator()
        collector = Collector(reader=reader, clock=clock, flags=flags, growth=growth, rates=rates)

        collector.warm_up()

        samples = []
        for _ in range(3):
            clock.advance(5.0)
            samples.append(collector.collect())

        assert len(samples) == 3
        for s in samples:
            assert 0.0 <= s.cpu_pct <= 100.0
            assert 0.0 <= s.ram_pct <= 100.0
            assert 0.0 <= s.disk_pct <= 100.0
            assert s.net_kbps >= 0.0
            assert s.during_incident is False
            assert s.llm_running is False


# ---------------------------------------------------------------------------
# Live test (opt-in)
# ---------------------------------------------------------------------------


@pytest.mark.live
class TestLiveCollector:
    def test_real_collector_three_reads(self) -> None:
        """Live test: real Collector.from_settings with SystemClock, 3 reads ~1s apart."""
        import psutil

        own = OwnProcessSet(psutil_module=psutil)
        reader = PsutilReader(disk_path="/", own=own, psutil_module=psutil)
        clock = SystemClock()
        settings = CollectorSettings(interval_s=1.0, growth_window_s=5.0)
        collector = Collector.from_settings(settings, reader=reader, clock=clock)

        collector.warm_up()

        samples = []
        for _ in range(3):
            time.sleep(1.0)
            samples.append(collector.collect())

        assert len(samples) == 3
        for s in samples:
            assert 0.0 <= s.cpu_pct <= 100.0
            assert 0.0 <= s.ram_pct <= 100.0
            assert 0.0 <= s.disk_pct <= 100.0
            assert s.net_kbps >= 0.0
            assert isinstance(s.during_incident, bool)
            assert isinstance(s.llm_running, bool)
            assert s.timestamp > 0.0

        # Timestamps increase
        for i in range(1, len(samples)):
            assert samples[i].timestamp > samples[i - 1].timestamp
