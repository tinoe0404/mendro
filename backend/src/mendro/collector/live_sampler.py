"""Shared live metrics sampler producing real Samples with collector rate calculators.

Placed in `mendro.collector` so both `mendro.planners.live` and
`mendro.verifier.live` can reuse it without violating `import-linter` contracts.
"""

from __future__ import annotations

from typing import Any

from mendro.collector.ports import NullFlags
from mendro.collector.rates import DiskGrowthTracker, RateCalculator
from mendro.models.clock import Clock
from mendro.models.core import Sample

# Disk growth needs >=3 points inside the sliding window for a real slope.
GROWTH_MIN_POINTS: int = 3


class LiveMetricsSampler:
    """Produces real Samples using a RawReader + collector rate calculators.

    No invented values: rates and disk growth come from observed deltas.
    """

    def __init__(
        self,
        *,
        reader: Any,
        clock: Clock,
        growth_window_s: float = 120.0,
        flags: Any = None,
    ) -> None:
        self._reader = reader
        self._clock = clock
        self._flags = flags or NullFlags()
        self._growth = DiskGrowthTracker(window_s=growth_window_s, min_points=GROWTH_MIN_POINTS)
        self._rates = RateCalculator()
        self._latest: Sample | None = None
        self._primed = False
        self._last_growth_pct_per_min: float | None = None

    def prime(self) -> None:
        """Prime reader and seed rate baselines (no Sample produced)."""
        self._growth = DiskGrowthTracker(
            window_s=self._growth._window_s, min_points=GROWTH_MIN_POINTS
        )
        self._rates = RateCalculator()
        self._latest = None
        self._primed = False
        self._last_growth_pct_per_min = None
        self._reader.prime()
        raw = self._reader.read()
        ts = self._clock.now()
        self._rates.update(ts, raw.net_bytes_total)
        self._growth.update(ts, raw.disk_pct)
        self._primed = True

    def sample(self) -> Sample:
        """Read fresh metrics and compute a real Sample."""
        if not self._primed:
            raise RuntimeError("prime() must be called first")
        raw = self._reader.read()
        ts = self._clock.now()
        net_kbps = self._rates.update(ts, raw.net_bytes_total)
        disk_growth = self._growth.update(ts, raw.disk_pct)
        # A real rate needs >=3 points still inside the sliding window; fewer
        # points (e.g. long intervals evicting the seed) mean unknown, not zero.
        self._last_growth_pct_per_min = (
            disk_growth if self._growth.point_count >= GROWTH_MIN_POINTS else None
        )
        sample = Sample(
            timestamp=ts,
            cpu_pct=raw.cpu_pct,
            ram_pct=raw.ram_pct,
            disk_pct=raw.disk_pct,
            disk_growth_pct_per_min=disk_growth,
            net_kbps=net_kbps,
            during_incident=self._flags.during_incident(),
            llm_running=self._flags.llm_running(),
        )
        self._latest = sample
        return sample

    def growth_pct_per_min(self) -> float | None:
        """Return disk growth rate, or None when not enough samples exist."""
        return self._last_growth_pct_per_min

    def latest(self) -> Sample:
        if self._latest is None:
            raise RuntimeError("no sample available")
        return self._latest

    def __call__(self) -> Sample:
        return self.latest()
