"""Report payload cache with LRU bounded and unbounded leak modes."""

from __future__ import annotations

import threading
from collections import OrderedDict

DEFAULT_CACHE_BOUND = 100


class ReportCache:
    """Thread-safe report cache supporting bounded LRU or unbounded growth."""

    def __init__(self, max_entries: int = DEFAULT_CACHE_BOUND) -> None:
        self._max_entries = max_entries
        self._cache: OrderedDict[str, str] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def max_entries(self) -> int:
        return self._max_entries

    def get(self, key: str) -> str | None:
        """Get cached payload for key and update LRU recency, or return None."""
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            return None

    def put(self, key: str, payload: str, unbounded: bool = False) -> None:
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
