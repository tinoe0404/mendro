"""Fake psutil module for testing OwnProcessSet without real process access.

Provides FakeProcess, FakePsutil, and the exception classes that OwnProcessSet
expects from the injected psutil module.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Exception hierarchy (mirrors psutil)
# ---------------------------------------------------------------------------


class Error(Exception):
    """Base psutil error."""


class NoSuchProcess(Error):
    """Process no longer exists."""

    def __init__(self, pid: int = -1, name: str = "", msg: str = "") -> None:
        self.pid = pid
        self.name = name
        self.msg = msg
        super().__init__(msg or f"process no longer exists (pid={pid})")


class ZombieProcess(NoSuchProcess):
    """Process is a zombie."""


class AccessDenied(Error):
    """Permission denied."""

    def __init__(self, pid: int = -1, name: str = "", msg: str = "") -> None:
        self.pid = pid
        self.name = name
        self.msg = msg
        super().__init__(msg or f"access denied (pid={pid})")


# ---------------------------------------------------------------------------
# Fake system metrics return structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FakeVirtualMemory:
    """Mimics psutil.virtual_memory() return value."""

    total: int = 16 * 1024 * 1024 * 1024  # 16 GiB
    available: int = 8 * 1024 * 1024 * 1024  # 8 GiB


@dataclass(frozen=True)
class FakeDiskUsage:
    """Mimics psutil.disk_usage(path) return value."""

    total: int = 100 * 1024 * 1024 * 1024
    used: int = 30 * 1024 * 1024 * 1024
    free: int = 70 * 1024 * 1024 * 1024
    percent: float = 30.0


@dataclass(frozen=True)
class FakeNetIOCounters:
    """Mimics psutil.net_io_counters(pernic=True) entry value."""

    bytes_sent: int = 1000
    bytes_recv: int = 2000


# ---------------------------------------------------------------------------
# Fake memory_info named tuple
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FakeMemoryInfo:
    """Mimics psutil's memory_info() return value."""

    rss: int = 0


# ---------------------------------------------------------------------------
# FakeProcess
# ---------------------------------------------------------------------------


@dataclass
class FakeProcess:
    """A scriptable stand-in for psutil.Process.

    Attributes:
        pid: Process ID.
        _name: Process name returned by name().
        _create_time: Creation timestamp returned by create_time().
        _children: Direct child processes.
        _cpu_values: Sequence of cpu_percent return values, consumed in order.
        _rss: Resident set size for memory_info().rss.
        _raise_on: Maps method name -> exception instance to raise on call.
    """

    pid: int
    _name: str = "test"
    _create_time: float = 1000.0
    _children: list[FakeProcess] = field(default_factory=list)
    _cpu_values: list[float] = field(default_factory=lambda: [0.0, 5.0])
    _rss: int = 1024
    _raise_on: dict[str, Error] = field(default_factory=dict)
    _cpu_call_index: int = field(default=0, repr=False)

    def name(self) -> str:
        if "name" in self._raise_on:
            raise self._raise_on["name"]
        return self._name

    def create_time(self) -> float:
        if "create_time" in self._raise_on:
            raise self._raise_on["create_time"]
        return self._create_time

    def children(self, recursive: bool = False) -> list[FakeProcess]:
        if "children" in self._raise_on:
            raise self._raise_on["children"]
        if recursive:
            result: list[FakeProcess] = []
            for child in self._children:
                result.append(child)
                result.extend(child.children(recursive=True))
            return result
        return list(self._children)

    def cpu_percent(self, interval: float | None = None) -> float:
        if "cpu_percent" in self._raise_on:
            raise self._raise_on["cpu_percent"]
        if self._cpu_call_index < len(self._cpu_values):
            val = self._cpu_values[self._cpu_call_index]
            self._cpu_call_index += 1
            return val
        # Repeat last value if script exhausted
        return self._cpu_values[-1] if self._cpu_values else 0.0

    def memory_info(self) -> FakeMemoryInfo:
        if "memory_info" in self._raise_on:
            raise self._raise_on["memory_info"]
        return FakeMemoryInfo(rss=self._rss)


# ---------------------------------------------------------------------------
# FakePsutil (the module-level interface)
# ---------------------------------------------------------------------------


class FakePsutil:
    """A fake psutil module that can be injected into OwnProcessSet.

    Usage:
        fake = FakePsutil(root=FakeProcess(pid=1))
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)
    """

    # Expose exception classes as attributes (like the real psutil module)
    Error = Error
    NoSuchProcess = NoSuchProcess
    ZombieProcess = ZombieProcess
    AccessDenied = AccessDenied

    def __init__(
        self,
        root: FakeProcess | None = None,
        all_processes: Sequence[FakeProcess] | None = None,
        system_cpu_values: Sequence[float] | None = None,
        cpu_count: int | None = 4,
        virtual_memory: FakeVirtualMemory | None = None,
        disk_usage: FakeDiskUsage | None = None,
        net_io_counters: dict[str, FakeNetIOCounters] | None = None,
    ) -> None:
        self._root: FakeProcess = root if root is not None else FakeProcess(pid=1)
        self._all_processes: list[FakeProcess] = list(all_processes or [])
        self._process_iter_called = False

        # System metric scriptable values
        self._system_cpu_values: list[float] = list(
            system_cpu_values if system_cpu_values is not None else [0.0, 50.0]
        )
        self._system_cpu_index: int = 0
        self._cpu_count: int | None = cpu_count
        self._virtual_memory: FakeVirtualMemory = (
            virtual_memory if virtual_memory is not None else FakeVirtualMemory()
        )
        self._disk_usage: FakeDiskUsage = disk_usage if disk_usage is not None else FakeDiskUsage()
        self._net_io_counters: dict[str, FakeNetIOCounters] = (
            dict(net_io_counters)
            if net_io_counters is not None
            else {
                "en0": FakeNetIOCounters(bytes_sent=1000, bytes_recv=2000),
                "lo0": FakeNetIOCounters(bytes_sent=5000, bytes_recv=5000),
            }
        )

        # Fault injection
        self._raise_on: dict[str, Exception] = {}

        # Call counters
        self.cpu_percent_calls: int = 0
        self.cpu_count_calls: int = 0
        self.virtual_memory_calls: int = 0
        self.disk_usage_calls: int = 0
        self.net_io_counters_calls: int = 0
        self.disk_usage_paths: list[str] = []

    @property
    def process_iter_called(self) -> bool:
        """Whether process_iter was ever called."""
        return self._process_iter_called

    def cpu_percent(self, interval: float | None = None) -> float:
        """System CPU percent measurement."""
        self.cpu_percent_calls += 1
        if "cpu_percent" in self._raise_on:
            raise self._raise_on["cpu_percent"]
        if self._system_cpu_index < len(self._system_cpu_values):
            val = self._system_cpu_values[self._system_cpu_index]
            self._system_cpu_index += 1
            return val
        return self._system_cpu_values[-1] if self._system_cpu_values else 0.0

    def cpu_count(self, logical: bool = True) -> int | None:
        """System CPU core count."""
        self.cpu_count_calls += 1
        if "cpu_count" in self._raise_on:
            raise self._raise_on["cpu_count"]
        return self._cpu_count

    def virtual_memory(self) -> FakeVirtualMemory:
        """System virtual memory counters."""
        self.virtual_memory_calls += 1
        if "virtual_memory" in self._raise_on:
            raise self._raise_on["virtual_memory"]
        return self._virtual_memory

    def disk_usage(self, path: str) -> FakeDiskUsage:
        """System disk usage counters for path."""
        self.disk_usage_calls += 1
        self.disk_usage_paths.append(path)
        if "disk_usage" in self._raise_on:
            raise self._raise_on["disk_usage"]
        return self._disk_usage

    def net_io_counters(self, pernic: bool = True) -> dict[str, FakeNetIOCounters]:
        """System network interface I/O counters."""
        self.net_io_counters_calls += 1
        if "net_io_counters" in self._raise_on:
            raise self._raise_on["net_io_counters"]
        return dict(self._net_io_counters)

    def Process(self, pid: int) -> FakeProcess:  # noqa: N802
        """Look up a process by pid, mimicking psutil.Process(pid)."""
        if pid == self._root.pid:
            return self._root
        # Search children recursively
        for child in self._root.children(recursive=True):
            if child.pid == pid:
                return child
        # Search all_processes
        for proc in self._all_processes:
            if proc.pid == pid:
                return proc
        raise NoSuchProcess(pid=pid)

    def process_iter(self, attrs: Sequence[str] | None = None) -> Iterator[FakeProcess]:
        """Iterate all known processes, mimicking psutil.process_iter()."""
        self._process_iter_called = True
        yield self._root
        yield from self._root.children(recursive=True)
        yield from self._all_processes
