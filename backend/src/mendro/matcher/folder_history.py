"""In-memory ring buffer tracking per-folder size history (Decision 0022, Option A)."""

from __future__ import annotations

from collections import deque
from typing import Literal

from mendro.evidence.base import EvidenceError
from mendro.models.clock import Clock, SystemClock
from mendro.models.interfaces import EvidenceSource

GrowthRate = float | Literal["unknown"]


class FolderGrowthTracker:
    """Tracks recent (timestamp, size_bytes) samples per folder in an in-memory ring buffer."""

    def __init__(self, clock: Clock | None = None, max_samples: int = 10) -> None:
        if max_samples < 2:
            raise ValueError(f"max_samples must be at least 2, got {max_samples}")
        self._clock: Clock = clock if clock is not None else SystemClock()
        self._max_samples = max_samples
        self._history: dict[str, deque[tuple[float, int]]] = {}

    def record(self, path: str, size_bytes: int) -> None:
        """Record a size reading for *path* at the current clock timestamp."""
        if size_bytes < 0:
            raise ValueError(f"size_bytes must be non-negative, got {size_bytes}")
        buf = self._history.get(path)
        if buf is None:
            buf = deque(maxlen=self._max_samples)
            self._history[path] = buf
        buf.append((self._clock.now(), size_bytes))

    def growth_bytes_per_min(self, path: str) -> GrowthRate:
        """Return growth rate in bytes/min, or 'unknown' when fewer than two samples exist."""
        buf = self._history.get(path)
        if buf is None or len(buf) < 2:
            return "unknown"
        t0, s0 = buf[0]
        t1, s1 = buf[-1]
        elapsed_s = t1 - t0
        if elapsed_s <= 0:
            return "unknown"
        return (s1 - s0) / (elapsed_s / 60.0)

    def sample_from_evidence(self, path: str, evidence: EvidenceSource) -> int | None:
        """Read *path* size from *evidence* and record it; return size_bytes or None on error."""
        try:
            info = evidence.path_info(path)
        except EvidenceError:
            return None
        raw_size = info.get("size_bytes")
        if isinstance(raw_size, bool) or not isinstance(raw_size, (int, float)):
            return None
        size_bytes = int(raw_size)
        if size_bytes < 0:
            return None
        self.record(path, size_bytes)
        return size_bytes
