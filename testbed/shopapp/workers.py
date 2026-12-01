"""Background workers and timing protocols for testbed shopapp."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

MAX_WORKERS: int = 16
TICK_WORK_ITERATIONS: int = 10_000


class Sleeper(Protocol):
    """Protocol for sleeping delays."""

    def sleep(self, seconds: float) -> None: ...


class ThreadLike(Protocol):
    """Minimal thread protocol for WorkerPool thread injection."""

    def start(self) -> None: ...
    def join(self, timeout: float | None = None) -> None: ...
    def is_alive(self) -> bool: ...


ThreadFactory = Callable[..., ThreadLike]


class TimeSleeper:
    """Real wall-clock sleeper using time.sleep."""

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class Worker:
    """A background worker performing fixed CPU workloads."""

    def __init__(self, worker_id: int) -> None:
        self.worker_id = worker_id

    def tick(self) -> int:
        """Perform a fixed CPU workload of TICK_WORK_ITERATIONS iterations."""
        total = 0
        for i in range(TICK_WORK_ITERATIONS):
            total = (total + i * 31) ^ (i & 0xFF)
        return total

    def run_loop(
        self,
        interval_s: float | Callable[[], float],
        sleeper: Sleeper,
        stop_event: threading.Event,
        max_ticks: int | None = None,
    ) -> int:
        """Run worker ticks until stop_event is set or max_ticks reached.

        Reads the current interval on every iteration when a callable is given.
        With interval <= 0, the worker spins without sleeping.
        """
        ticks = 0
        while not stop_event.is_set():
            self.tick()
            ticks += 1
            if max_ticks is not None and ticks >= max_ticks:
                break
            current_interval = interval_s() if callable(interval_s) else interval_s
            if current_interval > 0:
                sleeper.sleep(current_interval)
        return ticks


class WorkerPool:
    """Config-driven background worker pool with live reload support.

    Clamps the active worker count to MAX_WORKERS (16) and records clamping.
    Workers read the current interval on each loop iteration, and apply_config()
    dynamically starts extra threads or signals surplus ones to exit.
    """

    requested_count: int
    active_count: int
    interval_s: float
    clamped: bool
    sleeper: Sleeper

    def __init__(
        self,
        count: int,
        interval_s: float,
        sleeper: Sleeper | None = None,
        thread_factory: ThreadFactory | None = None,
    ) -> None:
        self.sleeper = sleeper if sleeper is not None else TimeSleeper()
        self._thread_factory: ThreadFactory = (
            thread_factory if thread_factory is not None else threading.Thread
        )
        self._workers: list[tuple[ThreadLike, threading.Event]] = []
        self._retired_threads: list[ThreadLike] = []
        self._lock = threading.Lock()
        self._is_running = False
        self._next_worker_id = 0
        self.requested_count = count
        self.interval_s = interval_s
        self.clamped = count > MAX_WORKERS
        self.active_count = min(max(0, count), MAX_WORKERS)

    def _current_interval(self) -> float:
        with self._lock:
            return self.interval_s

    def _spawn_worker_locked(self) -> tuple[ThreadLike, threading.Event]:
        self._next_worker_id += 1
        worker = Worker(worker_id=self._next_worker_id)
        stop_event = threading.Event()
        thread: Any = self._thread_factory(
            target=worker.run_loop,
            args=(self._current_interval, self.sleeper, stop_event),
            daemon=True,
        )
        return thread, stop_event

    def is_running(self) -> bool:
        with self._lock:
            return self._is_running

    @property
    def running_threads_count(self) -> int:
        with self._lock:
            return sum(1 for t, _ in self._workers if t.is_alive()) + sum(
                1 for t in self._retired_threads if t.is_alive()
            )

    def apply_config(self, background_workers: int, report_interval_s: float) -> None:
        """Update pool configuration live from AppConfig settings."""
        to_start: list[ThreadLike] = []
        with self._lock:
            self.requested_count = background_workers
            self.interval_s = report_interval_s
            self.clamped = background_workers > MAX_WORKERS
            self.active_count = min(max(0, background_workers), MAX_WORKERS)

            if self._is_running:
                while len(self._workers) < self.active_count:
                    t, ev = self._spawn_worker_locked()
                    self._workers.append((t, ev))
                    to_start.append(t)
                while len(self._workers) > self.active_count:
                    t, ev = self._workers.pop()
                    ev.set()
                    self._retired_threads.append(t)

        for t in to_start:
            t.start()

    def start(self) -> None:
        """Start background worker threads."""
        to_start: list[ThreadLike] = []
        with self._lock:
            if self._is_running:
                return
            self._workers.clear()
            self._retired_threads.clear()
            self._is_running = True
            for _ in range(self.active_count):
                t, ev = self._spawn_worker_locked()
                self._workers.append((t, ev))
                to_start.append(t)

        for t in to_start:
            t.start()

    def stop(self, timeout_s: float = 1.0) -> bool:
        """Signal all workers to stop and join all threads within timeout."""
        with self._lock:
            threads: list[ThreadLike] = []
            for t, ev in self._workers:
                ev.set()
                threads.append(t)
            threads.extend(self._retired_threads)
            self._workers.clear()
            self._retired_threads.clear()

        all_stopped = True
        for t in threads:
            t.join(timeout=timeout_s)
            if t.is_alive():
                all_stopped = False

        with self._lock:
            self._is_running = False

        return all_stopped
