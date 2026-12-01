"""Tests for background workers and pool (config_error defect)."""

from __future__ import annotations

import threading

from testbed.shopapp.workers import (
    MAX_WORKERS,
    Worker,
    WorkerPool,
)
from testbed.tests.conftest import FakeSleeper


class TestWorkerUnit:
    def test_worker_tick_performs_cpu_work(self) -> None:
        worker = Worker(worker_id=1)
        res1 = worker.tick()
        res2 = worker.tick()
        assert isinstance(res1, int)
        assert res1 == res2
        assert res1 != 0

    def test_worker_run_loop_sleeps_when_interval_positive(self) -> None:
        worker = Worker(worker_id=1)
        sleeper = FakeSleeper()
        stop_event = threading.Event()
        ticks = worker.run_loop(
            interval_s=2.5,
            sleeper=sleeper,
            stop_event=stop_event,
            max_ticks=4,
        )
        assert ticks == 4
        assert sleeper.sleeps == [2.5, 2.5, 2.5]

    def test_worker_run_loop_zero_interval_spins_without_sleep(self) -> None:
        worker = Worker(worker_id=1)
        sleeper = FakeSleeper()
        stop_event = threading.Event()
        ticks = worker.run_loop(
            interval_s=0.0,
            sleeper=sleeper,
            stop_event=stop_event,
            max_ticks=5,
        )
        assert ticks == 5
        # interval 0 means zero sleeps (spin mode)
        assert sleeper.sleeps == []

    def test_worker_run_loop_reads_live_interval_callable(self) -> None:
        worker = Worker(worker_id=1)
        sleeper = FakeSleeper()
        stop_event = threading.Event()
        intervals = [10.0, 2.0, 0.0]
        idx = 0

        def read_interval() -> float:
            nonlocal idx
            val = intervals[min(idx, len(intervals) - 1)]
            idx += 1
            return val

        ticks = worker.run_loop(
            interval_s=read_interval,
            sleeper=sleeper,
            stop_event=stop_event,
            max_ticks=4,
        )
        assert ticks == 4
        assert sleeper.sleeps == [10.0, 2.0]


class TestWorkerPoolUnit:
    def test_pool_clamps_at_max_workers_ceiling(self) -> None:
        pool = WorkerPool(count=32, interval_s=5.0)
        assert pool.clamped is True
        assert pool.active_count == MAX_WORKERS  # 16
        assert pool.requested_count == 32

    def test_pool_unclamped_within_limit(self) -> None:
        pool = WorkerPool(count=4, interval_s=10.0)
        assert pool.clamped is False
        assert pool.active_count == 4
        assert pool.requested_count == 4

    def test_apply_config_updates_pool_settings(self) -> None:
        pool = WorkerPool(count=1, interval_s=60.0)
        # Config error setting: interval 0 and many workers
        pool.apply_config(background_workers=24, report_interval_s=0.0)
        assert pool.clamped is True
        assert pool.active_count == 16
        assert pool.interval_s == 0.0

    def test_deterministic_single_start_and_stop_threads(self) -> None:
        """Single deterministic test starting real threads and joining cleanly."""
        pool = WorkerPool(count=2, interval_s=0.01)
        assert not pool.is_running()
        pool.start()
        assert pool.is_running()

        # Stop cleanly with timeout
        stopped = pool.stop(timeout_s=0.5)
        assert stopped is True
        assert not pool.is_running()
        assert pool.running_threads_count == 0

    def test_live_apply_config_scales_threads_with_fake_factory(self) -> None:
        """Raising/lowering count while running starts/stops worker threads and clamps at 16."""
        created: list[tuple[threading.Event, bool]] = []

        class FakeThread:
            def __init__(
                self, target: object, args: tuple[object, ...], daemon: bool
            ) -> None:
                _ = target, daemon
                stop_ev = args[2]
                assert isinstance(stop_ev, threading.Event)
                self.stop_event: threading.Event = stop_ev
                self.started = False
                self.joined = False
                created.append((self.stop_event, True))

            def start(self) -> None:
                self.started = True

            def join(self, timeout: float | None = None) -> None:
                _ = timeout
                self.joined = True

            def is_alive(self) -> bool:
                return self.started and not self.stop_event.is_set()

        threads: list[FakeThread] = []

        def fake_factory(
            *, target: object, args: tuple[object, ...], daemon: bool
        ) -> FakeThread:
            t = FakeThread(target=target, args=args, daemon=daemon)
            threads.append(t)
            return t

        pool = WorkerPool(count=1, interval_s=60.0, thread_factory=fake_factory)
        pool.start()
        assert len(threads) == 1
        assert threads[0].started is True

        # Raise count to 8 and interval to 0.0 while running
        pool.apply_config(background_workers=8, report_interval_s=0.0)
        assert len(threads) == 8
        assert all(t.started for t in threads)
        assert pool.interval_s == 0.0
        assert pool.active_count == 8

        # Lower count to 3 -> 5 surplus workers signalled to exit
        pool.apply_config(background_workers=3, report_interval_s=5.0)
        assert sum(1 for t in threads if t.stop_event.is_set()) == 5
        assert sum(1 for t in threads if not t.stop_event.is_set()) == 3
        assert pool.active_count == 3

        # Raise above MAX_WORKERS -> clamped at 16
        pool.apply_config(background_workers=24, report_interval_s=0.0)
        assert pool.clamped is True
        assert pool.active_count == MAX_WORKERS
        assert sum(1 for t in threads if not t.stop_event.is_set()) == MAX_WORKERS

        assert pool.stop(timeout_s=0.1) is True
        assert all(t.stop_event.is_set() and t.joined for t in threads)
