"""Collector: assembles one Sample per call from injected dependencies.

The Collector coordinates a RawReader, Clock, rate calculators and a
FlagProvider to produce frozen Sample objects. It contains no psutil,
sqlite3 or opentelemetry code and no scheduling. Storage and export
are NOT its job — the service wires those in.
"""

from __future__ import annotations

from mendro.collector.ports import FlagProvider, NullFlags, RawReader
from mendro.collector.rates import DiskGrowthTracker, RateCalculator
from mendro.config.settings import CollectorSettings
from mendro.models.clock import Clock
from mendro.models.core import Sample


class Collector:
    """Assembles one Sample per call from a reader, clock, calculators and flags.

    Usage::

        collector = Collector.from_settings(settings, reader, clock)
        collector.warm_up()
        sample = collector.collect()
    """

    def __init__(
        self,
        reader: RawReader,
        clock: Clock,
        flags: FlagProvider,
        growth: DiskGrowthTracker,
        rates: RateCalculator,
    ) -> None:
        """Initialize the Collector with injected dependencies.

        Args:
            reader: Raw hardware metric reader.
            clock: Time source for timestamps.
            flags: Provider for incident and LLM running flags.
            growth: Disk growth rate tracker (least-squares slope).
            rates: Network throughput calculator (cumulative counter to kbps).
        """
        self._reader = reader
        self._clock = clock
        self._flags = flags
        self._growth = growth
        self._rates = rates
        self._warmed_up = False

    @classmethod
    def from_settings(
        cls,
        settings: CollectorSettings,
        reader: RawReader,
        clock: Clock,
        flags: FlagProvider | None = None,
    ) -> Collector:
        """Build a Collector from settings with sensible defaults.

        Args:
            settings: Collector configuration.
            reader: Raw hardware metric reader.
            clock: Time source for timestamps.
            flags: Optional flag provider. Defaults to NullFlags (both False).

        Returns:
            Collector: Fully wired Collector instance (not yet warmed up).
        """
        growth = DiskGrowthTracker(window_s=settings.growth_window_s)
        rates = RateCalculator()
        return cls(
            reader=reader,
            clock=clock,
            flags=flags if flags is not None else NullFlags(),
            growth=growth,
            rates=rates,
        )

    @property
    def warmed_up(self) -> bool:
        """Whether warm_up() has completed successfully."""
        return self._warmed_up

    def warm_up(self) -> None:
        """Prime the reader and seed rate calculator baselines.

        Calls ``reader.prime()``, then one ``reader.read()`` whose reading is
        used only to seed the rate and growth baselines. The reading is not
        turned into a Sample. After warm-up the first real ``collect()`` has a
        valid network rate.

        Calling ``warm_up()`` again re-primes and resets both calculators.

        Raises:
            ReadError: If priming or the seed read fails. The Collector is
                left in a not-warmed-up state.
        """
        self._growth.reset()
        self._rates.reset()
        self._warmed_up = False

        self._reader.prime()
        raw = self._reader.read()

        ts = self._clock.now()
        self._rates.update(ts, raw.net_bytes_total)
        self._growth.update(ts, raw.disk_pct)

        self._warmed_up = True

    def collect(self) -> Sample:
        """Read fresh metrics and assemble a frozen Sample.

        Order: read first (ReadError propagates without touching calculator
        state), then timestamp, then update calculators, then read flags.

        Returns:
            Sample: Frozen metric sample.

        Raises:
            RuntimeError: If ``warm_up()`` has not completed successfully.
            ReadError: If reading raw metrics fails (no state is touched).
        """
        if not self._warmed_up:
            msg = "warm_up() must be called first"
            raise RuntimeError(msg)

        # Read first — if this fails, no calculator state is touched
        raw = self._reader.read()

        ts = self._clock.now()
        net_kbps = self._rates.update(ts, raw.net_bytes_total)
        disk_growth = self._growth.update(ts, raw.disk_pct)

        return Sample(
            timestamp=ts,
            cpu_pct=raw.cpu_pct,
            ram_pct=raw.ram_pct,
            disk_pct=raw.disk_pct,
            disk_growth_pct_per_min=disk_growth,
            net_kbps=net_kbps,
            during_incident=self._flags.during_incident(),
            llm_running=self._flags.llm_running(),
        )
