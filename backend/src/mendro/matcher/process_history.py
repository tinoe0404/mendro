"""In-memory ring buffer tracking per-process RAM% history (Decision 0024)."""

from __future__ import annotations

from collections import deque
from typing import Literal

from mendro.evidence.base import EvidenceError
from mendro.models.clock import Clock, SystemClock
from mendro.models.interfaces import EvidenceSource

MemoryRise = float | Literal["unknown"]


class ProcessMemoryTracker:
    """Tracks recent (timestamp, ram_pct) samples per process in an in-memory ring buffer."""

    def __init__(self, clock: Clock | None = None, max_samples: int = 10) -> None:
        if max_samples < 2:
            raise ValueError(f"max_samples must be at least 2, got {max_samples}")
        self._clock: Clock = clock if clock is not None else SystemClock()
        self._max_samples = max_samples
        self._history: dict[str, deque[tuple[float, float]]] = {}

    def record(self, name: str, ram_pct: float) -> None:
        """Record an instantaneous *ram_pct* reading for *name* at the current clock timestamp."""
        if ram_pct < 0:
            raise ValueError(f"ram_pct must be non-negative, got {ram_pct}")
        buf = self._history.get(name)
        if buf is None:
            buf = deque(maxlen=self._max_samples)
            self._history[name] = buf
        buf.append((self._clock.now(), float(ram_pct)))

    def ram_rise_pct(self, name: str) -> MemoryRise:
        """Return RAM% rise (latest - oldest) or 'unknown' when fewer than two samples exist."""
        buf = self._history.get(name)
        if buf is None or len(buf) < 2:
            return "unknown"
        t0, s0 = buf[0]
        t1, s1 = buf[-1]
        if t1 - t0 <= 0:
            return "unknown"
        return s1 - s0

    def sample_from_evidence(self, name: str, evidence: EvidenceSource) -> float | None:
        """Read instantaneous ram_pct from *evidence* and record it; return value or None."""
        try:
            info = evidence.process_info(name)
        except EvidenceError:
            return None
        raw_ram = info.get("ram_pct")
        if isinstance(raw_ram, bool) or not isinstance(raw_ram, (int, float)):
            return None
        ram_pct = float(raw_ram)
        if ram_pct < 0:
            return None
        self.record(name, ram_pct)
        return ram_pct
