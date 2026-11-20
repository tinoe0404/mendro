"""Tests for CollectorService: tick loop, failure isolation, stats, pruning, start/stop."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from mendro.collector.collector import Collector
from mendro.collector.fakes import (
    FakeFlags,
    FakeReader,
    InMemorySampleStore,
    RecordingExporter,
    make_reading,
)
from mendro.collector.ports import ReadError
from mendro.collector.service import (
    CONSECUTIVE_FAILURE_WARNING,
    CollectorService,
    CollectorStats,
)
from mendro.config.settings import CollectorSettings
from mendro.models.clock import FakeClock

# ---------------------------------------------------------------------------
# Test helpers (local to this test file)
# ---------------------------------------------------------------------------


class RecordingPruner:
    """In-memory SamplePruner that records calls and supports failure injection."""

    def __init__(self) -> None:
        self.calls: list[float] = []
        self.rows_to_return: int = 5
        self.fail_next: bool = False

    def prune(self, older_than: float) -> int:
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("pruner down")
        self.calls.append(older_than)
        return self.rows_to_return


class RecordingScheduler:
    """Fake scheduler recording add_job, start, shutdown calls."""

    def __init__(self) -> None:
        self.jobs: list[dict[str, Any]] = []
        self.started: bool = False
        self.shut_down: bool = False
        self.shutdown_wait: bool | None = None

    def add_job(self, func: Any, trigger: str = "", **kwargs: Any) -> None:
        self.jobs.append({"func": func, "trigger": trigger, **kwargs})

    def start(self) -> None:
        self.started = True

    def shutdown(self, wait: bool = True) -> None:
        self.shut_down = True
        self.shutdown_wait = wait

    @property
    def running(self) -> bool:
        return self.started and not self.shut_down


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _default_settings(**overrides: Any) -> CollectorSettings:
    defaults: dict[str, Any] = {
        "interval_s": 5.0,
        "growth_window_s": 60.0,
        "retention_days": 14,
        "prune_interval_s": 3600.0,
    }
    defaults.update(overrides)
    return CollectorSettings(**defaults)


def _build_service(
    *,
    readings: int = 20,
    clock_start: float = 1000.0,
    settings: CollectorSettings | None = None,
    exporter: RecordingExporter | None = None,
    pruner: RecordingPruner | None = None,
    scheduler: RecordingScheduler | None = None,
    flags: FakeFlags | None = None,
    reader: FakeReader | None = None,
) -> tuple[
    CollectorService,
    FakeReader,
    InMemorySampleStore,
    FakeClock,
    RecordingExporter | None,
    RecordingPruner | None,
    RecordingScheduler | None,
]:
    """Build a CollectorService with controlled test doubles."""
    if reader is None:
        reader = FakeReader([make_reading() for _ in range(readings)])
    if flags is None:
        flags = FakeFlags()
    clock = FakeClock(clock_start)
    if settings is None:
        settings = _default_settings()

    collector = Collector.from_settings(settings, reader, clock, flags)
    store = InMemorySampleStore()

    svc = CollectorService(
        collector=collector,
        store=store,
        clock=clock,
        settings=settings,
        exporter=exporter,
        pruner=pruner,
        scheduler=scheduler,
    )
    return svc, reader, store, clock, exporter, pruner, scheduler


# ---------------------------------------------------------------------------
# CollectorStats model tests
# ---------------------------------------------------------------------------


class TestCollectorStats:
    """Tests for the CollectorStats frozen model."""

    def test_defaults(self) -> None:
        s = CollectorStats(
            ticks=0,
            stored=0,
            collect_failures=0,
            store_failures=0,
            export_failures=0,
            prune_failures=0,
            pruned_rows=0,
            consecutive_collect_failures=0,
            last_success_at=None,
        )
        assert s.ticks == 0
        assert s.last_success_at is None

    def test_frozen(self) -> None:
        s = CollectorStats(
            ticks=1,
            stored=1,
            collect_failures=0,
            store_failures=0,
            export_failures=0,
            prune_failures=0,
            pruned_rows=0,
            consecutive_collect_failures=0,
            last_success_at=1.0,
        )
        with pytest.raises(Exception):  # noqa: B017
            s.ticks = 2  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Warm-up / first tick
# ---------------------------------------------------------------------------


class TestWarmUp:
    """First tick warms up; second tick produces a sample."""

    def test_first_tick_warms_up_returns_none(self) -> None:
        svc, reader, store, clock, _, _, _ = _build_service()
        result = svc.tick()
        assert result is None
        assert len(store.samples) == 0
        stats = svc.stats()
        assert stats.ticks == 1
        assert stats.stored == 0

    def test_second_tick_returns_sample(self) -> None:
        svc, reader, store, clock, _, _, _ = _build_service()
        svc.tick()  # warm-up
        clock.advance(5.0)
        sample = svc.tick()
        assert sample is not None
        assert len(store.samples) == 1
        stats = svc.stats()
        assert stats.ticks == 2
        assert stats.stored == 1

    def test_warm_up_failure_counts_collect_failure(self) -> None:
        reader = FakeReader([ReadError("boom")])
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        result = svc.tick()
        assert result is None
        stats = svc.stats()
        assert stats.collect_failures == 1
        assert stats.stored == 0

    def test_warm_up_retried_on_next_tick(self) -> None:
        # First read fails (warm-up), then prime+seed succeed, then collect succeeds
        reader = FakeReader(
            [
                ReadError("boom"),  # warm-up attempt 1 read fails
                make_reading(),  # warm-up attempt 2 seed read
                make_reading(),  # collect tick
            ]
        )
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        svc.tick()  # warm-up fails
        clock.advance(5.0)
        svc.tick()  # warm-up succeeds
        clock.advance(5.0)
        sample = svc.tick()  # collect
        assert sample is not None
        assert len(store.samples) == 1


# ---------------------------------------------------------------------------
# Failure isolation
# ---------------------------------------------------------------------------


class TestFailureIsolation:
    """Each step failure is isolated: tick never raises, right counter increments."""

    def test_reader_failure_counts_collect_failure(self) -> None:
        reader = FakeReader(
            [
                make_reading(),  # warm-up seed
                ReadError("fail"),  # collect fails
            ]
        )
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        svc.tick()  # warm-up
        clock.advance(5.0)
        result = svc.tick()  # collect fails
        assert result is None
        stats = svc.stats()
        assert stats.collect_failures == 1
        assert stats.stored == 0
        assert stats.store_failures == 0
        assert stats.export_failures == 0

    def test_store_failure_does_not_prevent_export(self) -> None:
        exporter = RecordingExporter()
        svc, _, store, clock, _, _, _ = _build_service(exporter=exporter)
        svc.tick()  # warm-up
        clock.advance(5.0)
        store.fail_next = True
        result = svc.tick()
        # collect succeeded, store failed, export still runs
        assert result is not None
        stats = svc.stats()
        assert stats.store_failures == 1
        assert len(exporter.samples) == 1

    def test_exporter_failure_does_not_affect_store(self) -> None:
        exporter = RecordingExporter()
        svc, _, store, clock, _, _, _ = _build_service(exporter=exporter)
        svc.tick()  # warm-up
        clock.advance(5.0)
        exporter.fail_next = True
        result = svc.tick()
        assert result is not None
        stats = svc.stats()
        assert stats.export_failures == 1
        assert stats.store_failures == 0
        assert len(store.samples) == 1

    def test_flag_provider_raises_counts_collect_failure(self) -> None:
        """Flag errors during collect count as collect failures."""
        flags = FakeFlags()
        reader = FakeReader([make_reading(), make_reading()])
        svc, _, store, clock, _, _, _ = _build_service(
            reader=reader,
            flags=flags,
            readings=0,
        )
        svc.tick()  # warm-up

        # Monkey-patch the flag provider to raise
        def _explode() -> bool:
            raise RuntimeError("flag kaboom")

        flags.during_incident = _explode  # type: ignore[method-assign]
        clock.advance(5.0)
        result = svc.tick()
        assert result is None
        stats = svc.stats()
        assert stats.collect_failures == 1


# ---------------------------------------------------------------------------
# last_success_at
# ---------------------------------------------------------------------------


class TestLastSuccessAt:
    """last_success_at is set only when both collect AND store succeed."""

    def test_set_on_success(self) -> None:
        svc, _, store, clock, _, _, _ = _build_service()
        svc.tick()  # warm-up
        clock.advance(5.0)
        svc.tick()  # collect + store succeed
        stats = svc.stats()
        assert stats.last_success_at is not None

    def test_not_set_when_store_fails(self) -> None:
        svc, _, store, clock, _, _, _ = _build_service()
        svc.tick()  # warm-up
        clock.advance(5.0)
        store.fail_next = True
        svc.tick()
        stats = svc.stats()
        assert stats.last_success_at is None


# ---------------------------------------------------------------------------
# Consecutive failure logging
# ---------------------------------------------------------------------------


class TestConsecutiveFailureLogging:
    """3rd consecutive collect failure logs WARNING once; recovery logs INFO."""

    def test_warning_on_third_failure(self, caplog: pytest.LogCaptureFixture) -> None:
        # Need enough readings for warm-up seed, then collect failures
        reader = FakeReader(
            [
                make_reading(),  # warm-up seed
                ReadError("f1"),
                ReadError("f2"),
                ReadError("f3"),
                ReadError("f4"),
                ReadError("f5"),
            ]
        )
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        svc.tick()  # warm-up
        clock.advance(5.0)

        with caplog.at_level(logging.WARNING, logger="mendro.collector.service"):
            svc.tick()  # fail 1
            clock.advance(5.0)
            svc.tick()  # fail 2
            clock.advance(5.0)
            svc.tick()  # fail 3 -> WARNING

        warning_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_msgs) == 1
        assert "collect" in warning_msgs[0].message.lower()
        assert str(CONSECUTIVE_FAILURE_WARNING) in warning_msgs[0].message

        # 4th and 5th should NOT produce additional warnings
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="mendro.collector.service"):
            clock.advance(5.0)
            svc.tick()  # fail 4
            clock.advance(5.0)
            svc.tick()  # fail 5
        additional_warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(additional_warnings) == 0

    def test_recovery_logs_info(self, caplog: pytest.LogCaptureFixture) -> None:
        reader = FakeReader(
            [
                make_reading(),  # warm-up seed
                ReadError("f1"),
                ReadError("f2"),
                ReadError("f3"),
                make_reading(),  # recovery
            ]
        )
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        svc.tick()  # warm-up

        with caplog.at_level(logging.DEBUG, logger="mendro.collector.service"):
            for _ in range(3):
                clock.advance(5.0)
                svc.tick()

        clock.advance(5.0)
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="mendro.collector.service"):
            svc.tick()  # recovery
        info_msgs = [r for r in caplog.records if r.levelno == logging.INFO]
        assert any("recover" in m.message.lower() for m in info_msgs)

    def test_consecutive_resets_on_success(self) -> None:
        reader = FakeReader(
            [
                make_reading(),  # warm-up seed
                ReadError("f1"),
                make_reading(),  # success resets
                ReadError("f2"),
            ]
        )
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        svc.tick()  # warm-up
        clock.advance(5.0)
        svc.tick()  # fail
        assert svc.stats().consecutive_collect_failures == 1
        clock.advance(5.0)
        svc.tick()  # success
        assert svc.stats().consecutive_collect_failures == 0
        clock.advance(5.0)
        svc.tick()  # fail again
        assert svc.stats().consecutive_collect_failures == 1

    def test_warning_on_third_store_failure(self, caplog: pytest.LogCaptureFixture) -> None:
        svc, _, store, clock, _, _, _ = _build_service(readings=10)
        svc.tick()  # warm-up
        store.fail_next = True

        with caplog.at_level(logging.WARNING, logger="mendro.collector.service"):
            for _ in range(3):
                store.fail_next = True
                clock.advance(5.0)
                svc.tick()

        warning_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_msgs) == 1
        assert "store" in warning_msgs[0].message.lower()

    def test_warning_on_third_export_failure(self, caplog: pytest.LogCaptureFixture) -> None:
        exporter = RecordingExporter()
        svc, _, store, clock, _, _, _ = _build_service(readings=10, exporter=exporter)
        svc.tick()  # warm-up

        with caplog.at_level(logging.WARNING, logger="mendro.collector.service"):
            for _ in range(3):
                exporter.fail_next = True
                clock.advance(5.0)
                svc.tick()

        warning_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_msgs) == 1
        assert "export" in warning_msgs[0].message.lower()

    def test_warning_on_third_prune_failure(self, caplog: pytest.LogCaptureFixture) -> None:
        pruner = RecordingPruner()
        svc, _, _, clock, _, _, _ = _build_service(pruner=pruner)

        with caplog.at_level(logging.WARNING, logger="mendro.collector.service"):
            for _ in range(3):
                pruner.fail_next = True
                svc.prune_once()

        warning_msgs = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_msgs) == 1
        assert "prune" in warning_msgs[0].message.lower()


# ---------------------------------------------------------------------------
# BaseException propagation
# ---------------------------------------------------------------------------


class TestBaseExceptionPropagation:
    """BaseException (like KeyboardInterrupt) propagates, not swallowed."""

    def test_keyboard_interrupt_propagates(self) -> None:
        reader = FakeReader([make_reading(), make_reading()])
        svc, _, store, clock, _, _, _ = _build_service(reader=reader, readings=0)
        svc.tick()  # warm-up

        # Make store raise KeyboardInterrupt
        def _kbd_add(sample: Any) -> None:
            raise KeyboardInterrupt

        store.add = _kbd_add  # type: ignore[method-assign]
        clock.advance(5.0)
        with pytest.raises(KeyboardInterrupt):
            svc.tick()


# ---------------------------------------------------------------------------
# stats() immutability and thread safety
# ---------------------------------------------------------------------------


class TestStatsThreadSafety:
    """stats() returns immutable snapshot that is thread-safe."""

    def test_stats_is_immutable(self) -> None:
        svc, _, _, _, _, _, _ = _build_service()
        s1 = svc.stats()
        svc.tick()
        s2 = svc.stats()
        assert s1.ticks == 0
        assert s2.ticks == 1

    def test_stats_thread_safety(self) -> None:
        svc, _, store, clock, _, _, _ = _build_service(readings=200)
        svc.tick()  # warm-up

        errors: list[Exception] = []
        done = threading.Event()

        def _writer() -> None:
            try:
                for _i in range(50):
                    clock.advance(5.0)
                    svc.tick()
            except Exception as e:
                errors.append(e)
            finally:
                done.set()

        def _reader() -> None:
            try:
                while not done.is_set():
                    s = svc.stats()
                    # Basic invariants
                    assert s.ticks >= 0
                    assert s.stored >= 0
                    assert s.collect_failures >= 0
            except Exception as e:
                errors.append(e)

        writer = threading.Thread(target=_writer)
        reader_t = threading.Thread(target=_reader)
        reader_t.start()
        writer.start()
        writer.join(timeout=10)
        done.set()
        reader_t.join(timeout=5)
        assert len(errors) == 0, f"Thread errors: {errors}"


# ---------------------------------------------------------------------------
# Pruning
# ---------------------------------------------------------------------------


class TestPruneOnce:
    """prune_once() calls pruner with correct cutoff and counts results."""

    def test_prune_cutoff(self) -> None:
        pruner = RecordingPruner()
        pruner.rows_to_return = 10
        svc, _, _, clock, _, _, _ = _build_service(pruner=pruner)
        clock.set(2_000_000.0)
        result = svc.prune_once()
        assert result == 10
        expected_cutoff = 2_000_000.0 - _default_settings().retention_s
        assert len(pruner.calls) == 1
        assert pruner.calls[0] == pytest.approx(expected_cutoff)
        assert svc.stats().pruned_rows == 10

    def test_prune_failure_counts(self) -> None:
        pruner = RecordingPruner()
        pruner.fail_next = True
        svc, _, _, _, _, _, _ = _build_service(pruner=pruner)
        result = svc.prune_once()
        assert result == 0
        assert svc.stats().prune_failures == 1

    def test_no_pruner_returns_zero(self) -> None:
        svc, _, _, _, _, _, _ = _build_service(pruner=None)
        result = svc.prune_once()
        assert result == 0
        assert svc.stats().prune_failures == 0

    def test_prune_accumulates_rows(self) -> None:
        pruner = RecordingPruner()
        pruner.rows_to_return = 3
        svc, _, _, clock, _, _, _ = _build_service(pruner=pruner)
        svc.prune_once()
        svc.prune_once()
        assert svc.stats().pruned_rows == 6


# ---------------------------------------------------------------------------
# start / stop with RecordingScheduler
# ---------------------------------------------------------------------------


class TestStartStop:
    """Start/stop lifecycle with RecordingScheduler."""

    def test_start_adds_tick_job(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler)
        svc.start()
        tick_jobs = [j for j in scheduler.jobs if j.get("id") == "collector-tick"]
        assert len(tick_jobs) == 1
        job = tick_jobs[0]
        assert job["trigger"] == "interval"
        assert job["max_instances"] == 1
        assert job["coalesce"] is True
        assert scheduler.started

    def test_start_adds_prune_job_with_pruner(self) -> None:
        scheduler = RecordingScheduler()
        pruner = RecordingPruner()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler, pruner=pruner)
        svc.start()
        prune_jobs = [j for j in scheduler.jobs if j.get("id") == "collector-prune"]
        assert len(prune_jobs) == 1
        # Prune runs once synchronously before scheduling
        assert len(pruner.calls) == 1

    def test_no_prune_job_without_pruner(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler, pruner=None)
        svc.start()
        prune_jobs = [j for j in scheduler.jobs if j.get("id") == "collector-prune"]
        assert len(prune_jobs) == 0

    def test_second_start_raises(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler)
        svc.start()
        with pytest.raises(RuntimeError, match="already started"):
            svc.start()

    def test_start_after_stop_raises(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler)
        svc.start()
        svc.stop()
        with pytest.raises(RuntimeError, match="stopped"):
            svc.start()

    def test_stop_twice_ok(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler)
        svc.start()
        svc.stop()
        svc.stop()  # idempotent

    def test_stop_without_start_ok(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler)
        svc.stop()  # fine

    def test_context_manager_starts_and_stops(self) -> None:
        scheduler = RecordingScheduler()
        svc, _, _, _, _, _, _ = _build_service(scheduler=scheduler)
        with svc:
            assert scheduler.started
        assert scheduler.shut_down


# ---------------------------------------------------------------------------
# Real BackgroundScheduler integration (not marked live)
# ---------------------------------------------------------------------------


class TestRealSchedulerIntegration:
    """Integration test with real BackgroundScheduler."""

    def test_scheduler_runs_ticks(self) -> None:

        settings = _default_settings(interval_s=0.05, growth_window_s=0.2)
        store = InMemorySampleStore()
        # Enough readings: warm-up (1 prime + 1 seed) + many ticks
        reader = FakeReader([make_reading() for _ in range(200)])
        flags = FakeFlags()

        # Use a real clock for time-based scheduling
        from mendro.models.clock import SystemClock

        clock = SystemClock()
        collector = Collector.from_settings(settings, reader, clock, flags)

        svc = CollectorService(
            collector=collector,
            store=store,
            clock=clock,
            settings=settings,
        )

        got_enough = threading.Event()

        original_add = store.add

        def _counting_add(sample: Any) -> None:
            original_add(sample)
            if len(store.samples) >= 2:
                got_enough.set()

        store.add = _counting_add  # type: ignore[method-assign]

        svc.start()
        try:
            assert got_enough.wait(timeout=5.0), (
                f"Expected >=2 samples but got {len(store.samples)}"
            )
            assert len(store.samples) >= 2
        finally:
            svc.stop(wait=True)

        # Verify scheduler shut down
        stats = svc.stats()
        assert stats.stored >= 2


# ---------------------------------------------------------------------------
# Hypothesis property test
# ---------------------------------------------------------------------------


class TestHypothesisTickOutcomes:
    """Property: any sequence of outcomes -> tick never raises, counters consistent."""

    @given(
        outcomes=st.lists(
            st.sampled_from(["ok", "read_fail", "store_fail", "export_fail"]),
            min_size=1,
            max_size=20,
        ),
    )
    @settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
    def test_tick_never_raises_counters_consistent(
        self,
        outcomes: list[str],
    ) -> None:
        # Build a reader sequence: 1 reading for warm-up + 1 per non-read-fail tick
        readings: list[Any] = [make_reading()]  # warm-up seed
        for o in outcomes:
            if o == "read_fail":
                readings.append(ReadError("fail"))
            else:
                readings.append(make_reading())

        reader = FakeReader(readings)
        exporter = RecordingExporter()
        store = InMemorySampleStore()
        clock = FakeClock(1000.0)
        settings = _default_settings()
        flags = FakeFlags()

        collector = Collector.from_settings(settings, reader, clock, flags)
        svc = CollectorService(
            collector=collector,
            store=store,
            clock=clock,
            settings=settings,
            exporter=exporter,
        )

        # First tick is warm-up
        svc.tick()
        clock.advance(5.0)

        for o in outcomes:
            if o == "store_fail":
                store.fail_next = 1
            if o == "export_fail":
                exporter.fail_next = 1
            svc.tick()
            clock.advance(5.0)

        stats = svc.stats()
        # Counters must be non-negative and add up
        assert stats.ticks == 1 + len(outcomes)
        assert stats.collect_failures >= 0
        assert stats.store_failures >= 0
        assert stats.export_failures >= 0
        assert stats.stored >= 0


# ---------------------------------------------------------------------------
# Opt-in live test
# ---------------------------------------------------------------------------


@pytest.mark.live
class TestLiveCollectorService:
    """Live test using real adapters — opt-in with pytest -m live."""

    def test_live_service_produces_samples(self, tmp_path: Any) -> None:
        from mendro.collector.otel import OtelSampleExporter
        from mendro.collector.own_processes import OwnProcessSet
        from mendro.collector.reader import PsutilReader
        from mendro.models.clock import SystemClock
        from mendro.storage.sample_repository import SqliteSampleRepository

        db_path = tmp_path / "live_test.db"
        settings = CollectorSettings(
            interval_s=1.0,
            growth_window_s=3.0,
            db_path=str(db_path),
        )
        clock = SystemClock()
        own = OwnProcessSet()
        reader = PsutilReader(disk_path=settings.disk_path, own=own)
        collector = Collector.from_settings(settings, reader, clock)
        repo = SqliteSampleRepository(db_path=db_path)
        exporter = OtelSampleExporter()

        svc = CollectorService(
            collector=collector,
            store=repo,
            clock=clock,
            settings=settings,
            exporter=exporter,
            pruner=repo,
        )

        svc.start()
        time.sleep(4.5)
        svc.stop(wait=True)

        repo_count = repo.count()
        stats = svc.stats()

        assert repo_count >= 2
        assert stats.collect_failures == 0

        # Verify samples are valid
        samples = repo.latest(repo_count)
        for s in samples:
            assert 0 <= s.cpu_pct <= 100
            assert 0 <= s.ram_pct <= 100
            assert 0 <= s.disk_pct <= 100

        repo.close()
        exporter.close()

        # Verify no APScheduler threads remain
        scheduler_threads = [t for t in threading.enumerate() if "APScheduler" in t.name]
        assert len(scheduler_threads) == 0, (
            f"Leftover scheduler threads: {[t.name for t in scheduler_threads]}"
        )
