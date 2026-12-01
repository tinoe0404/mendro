"""Report payload cache with LRU bounded and unbounded leak modes."""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Protocol

DEFAULT_CACHE_BOUND = 100
MAX_FILL_KB = 1_500_000


class _Clock(Protocol):
    def time(self) -> float: ...


class ReportCache:
    """Thread-safe report cache supporting bounded LRU or unbounded growth."""

    def __init__(self, max_entries: int = DEFAULT_CACHE_BOUND) -> None:
        self._max_entries = max_entries
        self._cache: OrderedDict[str, str | bytes] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def max_entries(self) -> int:
        return self._max_entries

    def get(self, key: str) -> str | bytes | None:
        """Get cached payload for key and update LRU recency, or return None."""
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            return None

    def put(self, key: str, payload: str | bytes, unbounded: bool = False) -> None:
        """Store payload for key.

        When unbounded is False, evicts oldest entry if count exceeds max_entries.
        When unbounded is True, never evicts entries.
        """
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._cache[key] = payload
                return
            self._cache[key] = payload
            if not unbounded and len(self._cache) > self._max_entries:
                self._cache.popitem(last=False)

    def __len__(self) -> int:
        with self._lock:
            return len(self._cache)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


class CacheFiller:
    """Clock-driven cache filler for accelerated memory_leak testing.

    Adds cache_fill_kb_per_s unique 1 KB entries per second when unbounded is True,
    never exceeding max_fill_kb (default MAX_FILL_KB = 1_500_000).
    """

    def __init__(
        self,
        cache: ReportCache,
        clock: _Clock,
        max_fill_kb: int = MAX_FILL_KB,
    ) -> None:
        self._cache = cache
        self._clock = clock
        self._max_fill_kb = max_fill_kb
        self._last_ts: float | None = None
        self._total_filled_kb = 0
        self._seq = 0
        self.clamped = False

    def step(self, *, unbounded: bool, kb_per_s: int) -> int:
        """Advance cache fill based on elapsed clock time and return KB added."""
        if not unbounded or kb_per_s <= 0:
            self._last_ts = None
            return 0

        now = float(self._clock.time())
        if self._last_ts is None:
            self._last_ts = now
            return 0

        elapsed = max(0.0, now - self._last_ts)
        desired_kb = int(elapsed * kb_per_s)
        if desired_kb <= 0:
            return 0

        self._last_ts = now
        remaining_kb = max(0, self._max_fill_kb - self._total_filled_kb)
        if desired_kb > remaining_kb:
            self.clamped = True
            desired_kb = remaining_kb

        for _ in range(desired_kb):
            self._seq += 1
            payload = f"{self._seq:012d}".encode("ascii").ljust(1024, b"X")
            self._cache.put(f"__fill_{self._seq}", payload, unbounded=True)
        self._total_filled_kb += desired_kb
        return desired_kb
