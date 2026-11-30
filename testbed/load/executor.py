"""Request executors for the load generator.

Provides:
- RequestExecutor protocol with submit(fn, arg) -> FutureLike.
- SyncExecutor: runs inline in the calling thread (for testing and single-worker).
- ThreadExecutor: wraps concurrent.futures.ThreadPoolExecutor (workers 1..8).
"""

from __future__ import annotations

import concurrent.futures
from collections.abc import Callable
from typing import Any, Protocol


class FutureLike(Protocol):
    """Protocol for a future-like result container."""

    def result(self) -> Any:
        """Return the result or raise the exception."""
        ...


class RequestExecutor(Protocol):
    """Protocol for request execution engines."""

    @property
    def workers(self) -> int:
        """Number of configured workers."""
        ...

    def submit(self, fn: Callable[[Any], Any], arg: Any) -> FutureLike:
        """Submit a task callable with a single argument, returning a FutureLike."""
        ...

    def shutdown(self, wait: bool = True) -> None:
        """Shut down the executor resources."""
        ...


class SyncFuture:
    """Synchronous future executing inline upon construction."""

    def __init__(self, fn: Callable[[Any], Any], arg: Any) -> None:
        self._exc: Exception | None = None
        self._val: Any = None
        try:
            self._val = fn(arg)
        except Exception as exc:  # noqa: BLE001
            self._exc = exc

    def result(self) -> Any:
        if self._exc is not None:
            raise self._exc
        return self._val


class SyncExecutor:
    """Synchronous executor that runs tasks inline in the calling thread."""

    @property
    def workers(self) -> int:
        return 1

    def submit(self, fn: Callable[[Any], Any], arg: Any) -> FutureLike:
        return SyncFuture(fn, arg)

    def shutdown(self, wait: bool = True) -> None:
        pass


class ThreadExecutor:
    """Thread-pool executor with validated worker count (1..8).

    Used exclusively from the CLI composition root in main() on the VM.
    Worker threads are initialized lazily upon first task submission.
    """

    def __init__(self, max_workers: int) -> None:
        if not (1 <= max_workers <= 8):
            raise ValueError(f"max_workers must be between 1 and 8, got {max_workers}")
        self._max_workers = max_workers
        self._pool: concurrent.futures.ThreadPoolExecutor | None = None

    @property
    def workers(self) -> int:
        return self._max_workers

    def _get_pool(self) -> concurrent.futures.ThreadPoolExecutor:
        if self._pool is None:
            self._pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=self._max_workers
            )
        return self._pool

    def submit(self, fn: Callable[[Any], Any], arg: Any) -> FutureLike:
        return self._get_pool().submit(fn, arg)

    def shutdown(self, wait: bool = True) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=wait)
            self._pool = None
