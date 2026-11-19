"""Tests for the collector smoke CLI (__main__.py)."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest

from mendro.collector.__main__ import HEADER, format_row, main
from mendro.collector.fakes import make_sample
from mendro.collector.own_processes import OwnUsage
from mendro.config.settings import CollectorSettings
from mendro.models.clock import FakeClock
from tests.collector.fake_psutil import FakeProcess, FakePsutil


class TestFormatRow:
    """Test format_row with known values and None."""

    def test_format_row_with_own_usage(self) -> None:
        sample = make_sample(
            timestamp=1700000000.0,
            cpu_pct=12.3,
            ram_pct=45.6,
            disk_pct=78.9,
            disk_growth_pct_per_min=1.2,
            net_kbps=345.6,
        )
        own_usage = OwnUsage(
            cpu_core_pct=5.4,
            rss_bytes=1024 * 1024,
            process_count=2,
            failed_count=0,
        )
        row = format_row(sample, own_usage)
        local_time_str = time.strftime("%H:%M:%S", time.localtime(1700000000.0))
        assert local_time_str in row
        assert "12.3" in row
        assert "45.6" in row
        assert "78.9" in row
        assert "1.2" in row
        assert "345.6" in row
        assert "2" in row
        assert "5.4" in row
        # Check alignment / length matches header
        assert len(row) == len(HEADER)

    def test_format_row_with_none_own_usage(self) -> None:
        sample = make_sample(
            timestamp=1700000000.0,
            cpu_pct=10.0,
            ram_pct=20.0,
            disk_pct=30.0,
            disk_growth_pct_per_min=0.0,
            net_kbps=0.0,
        )
        row = format_row(sample, None)
        assert "-" in row
        assert len(row) == len(HEADER)


class TestSmokeCLIMain:
    """Test main() behavior, argument parsing, error handling, and outputs."""

    def test_main_count_three_success(self) -> None:
        out = io.StringIO()
        fake_psutil = FakePsutil(
            root=FakeProcess(pid=1),
            system_cpu_values=[0.0, 10.0, 20.0, 30.0, 40.0],
        )
        clock = FakeClock(1000.0)
        sleep_calls: list[float] = []

        def mock_sleep(interval: float) -> None:
            sleep_calls.append(interval)
            clock.advance(interval)

        code = main(
            argv=["--count", "3", "--interval", "1.5"],
            out=out,
            clock=clock,
            sleep=mock_sleep,
            psutil_module=fake_psutil,
        )

        assert code == 0
        assert len(sleep_calls) == 3
        assert all(s == 1.5 for s in sleep_calls)

        output = out.getvalue().strip().split("\n")
        # Header + 3 sample rows
        assert len(output) == 4
        assert output[0] == HEADER
        for line in output[1:]:
            assert len(line) == len(HEADER)

    def test_main_defaults_match_collector_settings(self) -> None:
        """Defaults equal CollectorSettings defaults and are not hard-coded."""
        settings = CollectorSettings()
        out = io.StringIO()
        fake_psutil = FakePsutil(root=FakeProcess(pid=1))
        clock = FakeClock(1000.0)
        sleep_calls: list[float] = []

        def mock_sleep(interval: float) -> None:
            sleep_calls.append(interval)
            clock.advance(interval)

        code = main(
            argv=["--count", "1"],
            out=out,
            clock=clock,
            sleep=mock_sleep,
            psutil_module=fake_psutil,
        )
        assert code == 0
        assert len(sleep_calls) == 1
        assert sleep_calls[0] == settings.interval_s

    def test_main_warm_up_failure_returns_one(self) -> None:
        out = io.StringIO()
        fake_psutil = FakePsutil(root=FakeProcess(pid=1))
        # Inject error into cpu_percent
        fake_psutil._raise_on["cpu_percent"] = fake_psutil.Error("cpu sensor died")
        clock = FakeClock(1000.0)

        code = main(
            argv=["--count", "3"],
            out=out,
            clock=clock,
            psutil_module=fake_psutil,
        )

        assert code == 1
        text = out.getvalue()
        assert "warm-up failed: Failed to prime system CPU counters: cpu sensor died" in text

    def test_main_mid_run_read_error_continues(self) -> None:
        out = io.StringIO()
        fake_psutil = FakePsutil(
            root=FakeProcess(pid=1),
            system_cpu_values=[0.0, 10.0],
        )
        clock = FakeClock(1000.0)
        call_count = 0

        def mock_sleep(interval: float) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                # Trigger error on second tick read
                fake_psutil._raise_on["disk_usage"] = fake_psutil.Error("disk unmounted")
            else:
                fake_psutil._raise_on.pop("disk_usage", None)
            clock.advance(interval)

        code = main(
            argv=["--count", "3", "--interval", "1.0"],
            out=out,
            clock=clock,
            sleep=mock_sleep,
            psutil_module=fake_psutil,
        )

        assert code == 0
        lines = out.getvalue().strip().split("\n")
        assert len(lines) == 4
        assert lines[0] == HEADER
        assert "read failed: Failed to read disk usage" in lines[2]

    def test_main_all_rows_fail_returns_one(self) -> None:
        out = io.StringIO()
        fake_psutil = FakePsutil(root=FakeProcess(pid=1))
        clock = FakeClock(1000.0)

        # Let warm-up succeed, then make all subsequent reads fail
        call_count = 0

        def mock_sleep(interval: float) -> None:
            nonlocal call_count
            call_count += 1
            fake_psutil._raise_on["disk_usage"] = fake_psutil.Error("disk failure")
            clock.advance(interval)

        code = main(
            argv=["--count", "2"],
            out=out,
            clock=clock,
            sleep=mock_sleep,
            psutil_module=fake_psutil,
        )

        assert code == 1
        lines = out.getvalue().strip().split("\n")
        assert len(lines) == 3
        assert lines[0] == HEADER
        assert all("read failed:" in line for line in lines[1:])

    def test_main_keyboard_interrupt_returns_130(self) -> None:
        out = io.StringIO()
        fake_psutil = FakePsutil(root=FakeProcess(pid=1))
        clock = FakeClock(1000.0)

        def mock_sleep(interval: float) -> None:
            raise KeyboardInterrupt

        code = main(
            argv=["--count", "5"],
            out=out,
            clock=clock,
            sleep=mock_sleep,
            psutil_module=fake_psutil,
        )

        assert code == 130
        assert "stopped" in out.getvalue().lower()

    @pytest.mark.parametrize(
        "invalid_args",
        [
            ["--count", "0"],
            ["--count", "-1"],
            ["--interval", "0"],
            ["--interval", "-2.5"],
            ["--count", "abc"],
            ["--interval", "xyz"],
        ],
    )
    def test_main_invalid_args_exit_code_two(self, invalid_args: list[str]) -> None:
        with pytest.raises(SystemExit) as exc_info:
            main(argv=invalid_args, out=io.StringIO())
        assert exc_info.value.code == 2

    def test_main_writes_nothing_to_disk(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        out = io.StringIO()
        fake_psutil = FakePsutil(root=FakeProcess(pid=1))
        clock = FakeClock(1000.0)

        code = main(
            argv=["--count", "2"],
            out=out,
            clock=clock,
            sleep=lambda _: None,
            psutil_module=fake_psutil,
        )
        assert code == 0
        # Assert directory remains empty
        assert list(tmp_path.iterdir()) == []
