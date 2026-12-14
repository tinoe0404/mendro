"""Tests for V2-2 Linux metric verification parsers, tolerances, and CLI."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from mendro.collector.ports import RawReading
from mendro.collector.verify import (
    VerifyTolerances,
    compare_metric,
    format_verify_report,
    parse_df_disk_pct,
    parse_free_ram_pct,
    parse_mpstat_cpu_busy_pct,
    parse_proc_net_dev_bytes,
    run_verification,
)
from mendro.collector.verify_cli import SubprocessCommandRunner, main, validate_allowed_command

SAMPLE_FREE = """\
               total        used        free      shared  buff/cache   available
Mem:     12456787968   512000000  9500000000    12000000  2444787968 11956787968
Swap:              0           0           0
"""

SAMPLE_DF = """\
Filesystem     1024-blocks      Used Available Capacity Mounted on
/dev/loop0         2015232   1072128    822248      54% /sandbox
"""

SAMPLE_MPSTAT = """\
Linux 6.8.0-49-generic (mendrovn) \t12/01/2026 \t_aarch64_\t(4 CPU)

12:00:00 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle
12:00:01 PM  all   22.50    0.00    3.50    0.25    0.00    0.00    0.00    0.00    0.00   73.75
Average:     all   22.50    0.00    3.50    0.25    0.00    0.00    0.00    0.00    0.00   73.75
"""

SAMPLE_PROC_NET_DEV = (
    "Inter-|   Receive                                                |  Transmit\n"
    " face |bytes    packets errs drop fifo frame compressed multicast"
    "|bytes    packets errs drop fifo colls carrier compressed\n"
    "    lo: 1234567 1000 0 0 0 0 0 0 1234567 1000 0 0 0 0 0 0\n"
    "  enp0s1:  5000   50 0 0 0 0 0 0    2000   20 0 0 0 0 0 0\n"
)


class FakeSleeper:
    def __init__(self) -> None:
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


class FakeRawReader:
    def __init__(self, readings: list[RawReading]) -> None:
        self._readings = list(readings)
        self._idx = 0
        self.primed = False

    def prime(self) -> None:
        self.primed = True

    def read(self) -> RawReading:
        if self._idx < len(self._readings):
            val = self._readings[self._idx]
            self._idx += 1
            return val
        return self._readings[-1]


class FakeCommandRunner:
    def __init__(self, responses: dict[tuple[str, ...], list[str]]) -> None:
        self._responses = {k: list(v) for k, v in responses.items()}
        self.calls: list[tuple[str, ...]] = []

    def run(self, args: Sequence[str]) -> str:
        key = tuple(args)
        self.calls.append(key)
        vals = self._responses[key]
        if len(vals) > 1:
            return vals.pop(0)
        return vals[0]


class FakeChild:
    def __init__(self, pid: int = 4242) -> None:
        self.pid = pid
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


class FakeSpawner:
    def __init__(self, pid: int = 4242) -> None:
        self.pid = pid
        self.children: list[FakeChild] = []
        self.max_seconds_seen: list[float] = []

    def start_busy_child(self, max_seconds: float) -> FakeChild:
        self.max_seconds_seen.append(max_seconds)
        child = FakeChild(pid=self.pid)
        self.children.append(child)
        return child


# --- Parser tests ---


def test_parse_free_ram_pct_valid_and_malformed() -> None:
    pct = parse_free_ram_pct(SAMPLE_FREE)
    expected = (12456787968 - 11956787968) / 12456787968 * 100.0
    assert pct == pytest.approx(expected)

    with pytest.raises(ValueError, match="Mem"):
        parse_free_ram_pct("Swap: 0 0 0\n")

    with pytest.raises(ValueError):
        parse_free_ram_pct("Mem: bad data\n")


def test_parse_df_disk_pct_valid_and_malformed() -> None:
    assert parse_df_disk_pct(SAMPLE_DF) == pytest.approx(54.0)

    with pytest.raises(ValueError):
        parse_df_disk_pct("Filesystem Size Used Avail Capacity Mounted on\n")

    with pytest.raises(ValueError):
        parse_df_disk_pct("only header\n/dev/loop0 100 50 50 bad /sandbox\n")


def test_parse_mpstat_cpu_busy_pct_valid_and_malformed() -> None:
    assert parse_mpstat_cpu_busy_pct(SAMPLE_MPSTAT) == pytest.approx(26.25)

    with pytest.raises(ValueError):
        parse_mpstat_cpu_busy_pct("Linux 6.8\nno cpu line\n")

    with pytest.raises(ValueError):
        parse_mpstat_cpu_busy_pct("Average: all 10.0 not_a_float\n")


def test_parse_proc_net_dev_bytes_excludes_loopback() -> None:
    total = parse_proc_net_dev_bytes(SAMPLE_PROC_NET_DEV)
    assert total == 7000

    with pytest.raises(ValueError):
        parse_proc_net_dev_bytes("only one line\n")


# --- Tolerance comparison tests ---


def test_compare_metric_within_and_outside_tolerance() -> None:
    ok = compare_metric("cpu_pct", 25.0, 26.25, tolerance=5.0)
    assert ok.passed is True
    assert ok.delta == pytest.approx(-1.25)

    bad = compare_metric("ram_pct", 6.0, 4.0, tolerance=1.0)
    assert bad.passed is False
    assert bad.delta == pytest.approx(2.0)

    net = compare_metric("net_kbps", 0.5, 0.4, tolerance=None, unit="kbps")
    assert net.passed is None


# --- Verification & own-process demo tests ---


def test_run_verification_passes_within_tolerances_and_stops_child() -> None:
    events: list[str] = []

    class TrackingReader(FakeRawReader):
        def read(self) -> RawReading:
            events.append("read")
            return super().read()

    class TrackingRunner(FakeCommandRunner):
        def run(self, args: Sequence[str]) -> str:
            events.append(f"cmd:{args[0]}")
            return super().run(args)

    reader = TrackingReader(
        [
            RawReading(cpu_pct=25.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=5000),
            RawReading(cpu_pct=26.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=7000),
            RawReading(cpu_pct=48.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=7000),
            RawReading(cpu_pct=26.5, ram_pct=4.0, disk_pct=53.5, net_bytes_total=7000),
        ]
    )
    runner = TrackingRunner(
        {
            ("cat", "/proc/net/dev"): [
                SAMPLE_PROC_NET_DEV,
                SAMPLE_PROC_NET_DEV.replace("5000", "7000"),
            ],
            ("mpstat", "2", "1"): [
                SAMPLE_MPSTAT,
                # System CPU jumps to 50% busy when child runs
                SAMPLE_MPSTAT.replace("73.75", "50.00"),
            ],
            ("free", "-b"): [SAMPLE_FREE],
            ("df", "-P", "/sandbox"): [SAMPLE_DF],
        }
    )
    sleeper = FakeSleeper()
    spawner = FakeSpawner(pid=4242)

    report = run_verification(
        reader=reader,
        runner=runner,
        sleeper=sleeper,
        spawner=spawner,
        disk_path="/sandbox",
        tolerances=VerifyTolerances(),
        sample_window_s=2.0,
        excluded_pids_fn=lambda: (100, 4242),
        children_errors_fn=lambda: 0,
    )

    assert reader.primed is True
    assert report.passed is True
    assert report.own_process_demo.passed is True
    assert report.own_process_demo.child_pid == 4242
    assert 4242 in report.own_process_demo.excluded_pids
    assert report.own_process_demo.children_errors == 0
    assert spawner.children[0].stopped is True
    assert spawner.max_seconds_seen == [20.0]
    # Same-window ordering: read(start) -> mpstat -> read(end)
    assert events[:4] == ["cmd:cat", "read", "cmd:mpstat", "read"]
    text = format_verify_report(report)
    assert "VM output, pasted by developer" in text
    assert "PASS" in text
    assert "4242" in text


def test_run_verification_fails_when_own_process_not_excluded() -> None:
    reader = FakeRawReader(
        [
            RawReading(cpu_pct=25.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=5000),
            RawReading(cpu_pct=26.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=5000),
            RawReading(cpu_pct=26.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=5000),
            # Collector CPU jumped to 48% (failed to exclude busy child!)
            RawReading(cpu_pct=48.0, ram_pct=4.0, disk_pct=53.5, net_bytes_total=5000),
        ]
    )
    runner = FakeCommandRunner(
        {
            ("cat", "/proc/net/dev"): [SAMPLE_PROC_NET_DEV],
            ("mpstat", "2", "1"): [
                SAMPLE_MPSTAT,
                SAMPLE_MPSTAT.replace("73.75", "50.00"),
            ],
            ("free", "-b"): [SAMPLE_FREE],
            ("df", "-P", "/sandbox"): [SAMPLE_DF],
        }
    )
    spawner = FakeSpawner()

    report = run_verification(
        reader=reader,
        runner=runner,
        sleeper=FakeSleeper(),
        spawner=spawner,
        disk_path="/sandbox",
    )

    assert report.own_process_demo.passed is False
    assert report.passed is False
    assert spawner.children[0].stopped is True


def test_own_process_set_counts_children_errors() -> None:
    from mendro.collector.own_processes import OwnProcessSet

    class FakePsutilError(Exception):
        pass

    class FakeNoSuchProcess(FakePsutilError):
        pass

    class FakeRootProc:
        pid = 100

        def create_time(self) -> float:
            return 1.0

        def children(self, recursive: bool = True) -> list[Any]:
            _ = recursive
            raise FakePsutilError("access denied")

        def cpu_percent(self, interval: float | None = None) -> float:
            _ = interval
            return 1.0

        def memory_info(self) -> Any:
            return type("Mem", (), {"rss": 1024})()

    class FakePsutil:
        Error = FakePsutilError
        NoSuchProcess = FakeNoSuchProcess

        def Process(self, pid: int) -> FakeRootProc:
            _ = pid
            return FakeRootProc()

    own = OwnProcessSet(psutil_module=FakePsutil(), root_pid=100)
    own.prime()
    assert own.children_errors == 1
    assert own.excluded_pids == (100,)


# --- CommandRunner allowlist & CLI tests ---


@pytest.mark.parametrize(
    "bad_cmd",
    [
        [],
        ["rm", "-rf", "/"],
        ["bash", "-c", "free"],
        ["cat", "/etc/passwd"],
        ["top", "-b", "-n", "1"],
    ],
)
def test_command_runner_allowlist_rejects_disallowed_commands(
    bad_cmd: list[str],
) -> None:
    with pytest.raises(ValueError):
        validate_allowed_command(bad_cmd)

    runner = SubprocessCommandRunner(run_fn=lambda *_a, **_kw: None)
    with pytest.raises(ValueError):
        runner.run(bad_cmd)


def test_command_runner_uses_argument_list_without_shell() -> None:
    recorded: list[tuple[list[str], dict[str, Any]]] = []

    class FakeProc:
        stdout = SAMPLE_FREE

    def fake_run(cmd: list[str], **kwargs: Any) -> FakeProc:
        recorded.append((cmd, kwargs))
        return FakeProc()

    runner = SubprocessCommandRunner(run_fn=fake_run)
    out = runner.run(["free", "-b"])
    assert out == SAMPLE_FREE
    assert recorded[0][0] == ["free", "-b"]
    assert recorded[0][1]["shell"] is False


def test_cli_refuses_on_non_linux(capsys: object) -> None:
    rc = main([], platform_system="Darwin")
    assert rc != 0
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "linux" in out.lower()
