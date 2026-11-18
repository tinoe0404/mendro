"""System metric reader using psutil with own-process load exclusion.

This module is the second and final collector module permitted to import psutil.

Design Notes:
- ``psutil.cpu_percent(interval=None)`` compares against the previous call
  in the same process. Only this reader should call ``psutil.cpu_percent`` in
  the agent runtime to avoid baseline contention.
- **Own-load subtraction & clamping:** Because processes are sampled at slightly
  different instants and RSS counts shared memory pages across parent and child,
  own-load subtraction can overshoot (resulting in negative numbers). Clamping
  at 0.0 is the deliberate, truthful design response.
- **Network subtraction limit:** psutil provides no per-process network I/O
  counters, so Mendro's own network usage cannot be subtracted. Loopback interfaces
  (``lo``, ``lo0``) are excluded to prevent local dashboard/relaying traffic from
  polluting host statistics.
- **macOS APFS note:** APFS dynamically shares free space across volumes within
  a container. Therefore, ``disk_pct`` on macOS is indicative rather than an
  exclusive physical allocation.
"""

from __future__ import annotations

import math
from typing import Any, Protocol, runtime_checkable

import psutil as _psutil_default

from mendro.collector.own_processes import OwnUsage
from mendro.collector.ports import RawReading, ReadError

LOOPBACK_INTERFACES: frozenset[str] = frozenset({"lo", "lo0"})


@runtime_checkable
class OwnUsageSource(Protocol):
    """Protocol for querying resource usage of Mendro's own processes."""

    def prime(self) -> None:
        """Establish initial CPU baseline counters for own processes."""
        ...

    def measure(self) -> OwnUsage:
        """Return fresh aggregated resource usage of own processes."""
        ...


class PsutilReader:
    """Reads system CPU, RAM, disk, and network counters, subtracting own load.

    Implements the ``RawReader`` protocol. Performs read-only system queries and
    never fabricates numbers: any system failure or invalid metric raises ``ReadError``.
    """

    def __init__(
        self,
        disk_path: str,
        own: OwnUsageSource,
        psutil_module: Any = _psutil_default,
        # Any: psutil has no typing.Protocol we can narrow to without over-constraining fakes
    ) -> None:
        """Initialize PsutilReader.

        Args:
            disk_path: Filesystem path to monitor for disk usage. Must not be blank.
            own: Provider of Mendro's own resource usage.
            psutil_module: Injected psutil module (or fake for testing).

        Raises:
            ValueError: If disk_path is blank or whitespace-only.
        """
        if not disk_path or not disk_path.strip():
            msg = "disk_path must not be blank or empty"
            raise ValueError(msg)

        self._disk_path: str = disk_path.strip()
        self._own: OwnUsageSource = own
        self._psutil: Any = psutil_module
        self._last_own_usage: OwnUsage | None = None

    @property
    def last_own_usage(self) -> OwnUsage | None:
        """Return the own-process usage measured during the most recent read, if any."""
        return self._last_own_usage

    def prime(self) -> None:
        """Prime system and own CPU counters before sampling begins.

        Raises:
            ReadError: If priming the system CPU counters fails.
        """
        try:
            self._psutil.cpu_percent(interval=None)
        except (self._psutil.Error, OSError) as exc:
            msg = f"Failed to prime system CPU counters: {exc}"
            raise ReadError(msg) from exc

        self._own.prime()

    def read(self) -> RawReading:
        """Read fresh raw system metrics, subtracting Mendro's own load.

        Returns:
            RawReading: Validated frozen metric snapshot.

        Raises:
            ReadError: If any system metric cannot be read or is invalid.
        """
        # 1. Query own-process load once per read
        own_usage = self._own.measure()
        self._last_own_usage = own_usage

        # 2. CPU
        try:
            ncpu = self._psutil.cpu_count(logical=True)
        except (self._psutil.Error, OSError) as exc:
            msg = f"Failed to read CPU core count: {exc}"
            raise ReadError(msg) from exc

        if ncpu is None or ncpu < 1:
            msg = f"invalid CPU count: {ncpu}"
            raise ReadError(msg)

        try:
            raw_cpu = self._psutil.cpu_percent(interval=None)
        except (self._psutil.Error, OSError) as exc:
            msg = f"Failed to read system CPU percent: {exc}"
            raise ReadError(msg) from exc

        busy_core_pct = raw_cpu * ncpu
        cpu_pct = self._to_pct((busy_core_pct - own_usage.cpu_core_pct) / ncpu, "cpu_pct")

        # 3. RAM
        try:
            vm = self._psutil.virtual_memory()
        except (self._psutil.Error, OSError) as exc:
            msg = f"Failed to read virtual memory: {exc}"
            raise ReadError(msg) from exc

        if vm.total <= 0:
            msg = f"invalid virtual memory total: {vm.total}"
            raise ReadError(msg)

        used_bytes = vm.total - vm.available
        ram_pct = self._to_pct((used_bytes - own_usage.rss_bytes) / vm.total * 100.0, "ram_pct")

        # 4. Disk
        try:
            du = self._psutil.disk_usage(self._disk_path)
        except (self._psutil.Error, OSError) as exc:
            msg = f"Failed to read disk usage for '{self._disk_path}': {exc}"
            raise ReadError(msg) from exc

        capacity = du.used + du.free
        if capacity <= 0:
            msg = f"invalid disk capacity (used + free <= 0) for '{self._disk_path}': {capacity}"
            raise ReadError(msg)

        disk_pct = self._to_pct(du.used / capacity * 100.0, "disk_pct")

        # 5. Network
        try:
            nics = self._psutil.net_io_counters(pernic=True)
        except (self._psutil.Error, OSError) as exc:
            msg = f"Failed to read network counters: {exc}"
            raise ReadError(msg) from exc

        net_bytes_total = 0
        if nics:
            for nic_name, counters in nics.items():
                if nic_name not in LOOPBACK_INTERFACES:
                    net_bytes_total += counters.bytes_sent + counters.bytes_recv

        return RawReading(
            cpu_pct=cpu_pct,
            ram_pct=ram_pct,
            disk_pct=disk_pct,
            net_bytes_total=net_bytes_total,
        )

    def _to_pct(self, val: float, name: str) -> float:
        """Validate and clamp a computed percentage float into [0.0, 100.0].

        Args:
            val: Computed raw percentage value.
            name: Metric name for error reporting.

        Returns:
            float: Value clamped to [0.0, 100.0].

        Raises:
            ReadError: If the computed value is not finite (NaN or inf).
        """
        if not math.isfinite(val):
            msg = f"{name} must be a finite number, got {val}"
            raise ReadError(msg)

        return max(0.0, min(100.0, float(val)))
