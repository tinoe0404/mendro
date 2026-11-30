"""Background workers and timing protocols for testbed shopapp."""

from __future__ import annotations

import threading
import time
from typing import Protocol

MAX_WORKERS: int = 16
TICK_WORK_ITERATIONS: int = 10_000


class Sleeper(Protocol):
    """Protocol for sleeping delays."""

    def sleep(self, seconds: float) -> None: ...


class TimeSleeper:
    """Real wall-clock sleeper using time.sleep."""

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class Worker:
    """A background worker performing small fixed CPU workloads."""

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
        interval_s: float,
        sleeper: Sleeper,
        stop_event: threading.Event,
        max_ticks: int | None = None,
    ) -> int:
        """Run worker ticks in a loop until stop_event is set or max_ticks reached.

        With interval_s <= 0, the worker spins without sleeping.
        """
        ticks = 0
        while not stop_event.is_set():
            self.tick()
            ticks += 1
            if max_ticks is not None and ticks >= max_ticks:
                break
            if interval_s > 0:
                sleeper.sleep(interval_s)
        return ticks


class WorkerPool:
    """Config-driven background worker pool.

    Clamps the active worker count to a hard ceiling constant (MAX_WORKERS = 16)
    and records that it clamped. With interval_s == 0, workers spin without sleeping.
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
    ) -> None:
        self.sleeper = sleeper if sleeper is not None else TimeSleeper()
        self._threads: list[threading.Thread] = []
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._is_running = False
        self.requested_count = count
        self.interval_s = interval_s
        self.clamped = count > MAX_WORKERS
        self.active_count = min(max(0, count), MAX_WORKERS)

    def is_running(self) -> bool:
        with self._lock:
            return self._is_running

    @property
    def running_threads_count(self) -> int:
        with self._lock:
            return sum(1 for t in self._threads if t.is_alive())

    def apply_config(self, background_workers: int, report_interval_s: float) -> None:
        """Update pool configuration from AppConfig settings."""
        with self._lock:
            self.requested_count = background_workers
            self.interval_s = report_interval_s
            self.clamped = background_workers > MAX_WORKERS
            self.active_count = min(max(0, background_workers), MAX_WORKERS)

    def start(self) -> None:
        """Start background worker threads."""
        with self._lock:
            if self._is_running:
                return
            self._stop_event.clear()
            self._threads.clear()
            self._is_running = True
            for i in range(self.active_count):
                worker = Worker(worker_id=i + 1)
                t = threading.Thread(
                    target=worker.run_loop,
                    args=(self.interval_s, self.sleeper, self._stop_event),
                    daemon=True,
                )
                self._threads.append(t)
                t.start()

    def stop(self, timeout_s: float = 1.0) -> bool:
        """Signal workers to stop and join all threads within timeout."""
        with self._lock:
            self._stop_event.set()
            threads = list(self._threads)

        all_stopped = True
        for t in threads:
            t.join(timeout=timeout_s)
            if t.is_alive():
                all_stopped = False

        with self._lock:
            self._threads.clear()
            self._is_running = False

        return all_stopped
